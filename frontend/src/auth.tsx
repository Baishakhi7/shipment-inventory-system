/*
 * Who is logged in? Shared with every component through React Context.
 *
 * Usage in any component:
 *   const { user, login, logout } = useAuth();
 *   if (user?.role === "admin") { ... }
 *
 * The token is kept in localStorage so a page refresh doesn't log you out.
 * (Trade-off: localStorage can be read by JavaScript, so an XSS bug could
 * steal it. The stricter option is an httpOnly cookie. Fine for this project;
 * worth mentioning in interviews.)
 */
import { createContext, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";

import {
  authApi,
  readStorage,
  setUnauthorizedHandler,
  TOKEN_KEY,
  USER_KEY,
  writeStorage,
} from "./api";

export type Role = "admin" | "staff" | "customer";

export interface User {
  id: number;
  name: string;
  email: string;
  role: Role;
}

interface AuthContextValue {
  user: User | null;
  login: (email: string, password: string) => Promise<void>;
  register: (name: string, email: string, password: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function loadSavedUser(): User | null {
  const raw = readStorage(USER_KEY);
  if (!raw || !readStorage(TOKEN_KEY)) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(loadSavedUser);

  const logout = () => {
    writeStorage(TOKEN_KEY, null);
    writeStorage(USER_KEY, null);
    setUser(null);
  };

  // If any API says 401 (expired / invalid token) -> back to the login screen
  useEffect(() => {
    setUnauthorizedHandler(logout);
  }, []);

  const login = async (email: string, password: string) => {
    // OAuth2 login expects a FORM (username + password), not JSON
    const form = new URLSearchParams();
    form.append("username", email);
    form.append("password", password);

    const response = await authApi.post("/auth/login", form);

    writeStorage(TOKEN_KEY, response.data.access_token);
    writeStorage(USER_KEY, JSON.stringify(response.data.user));
    setUser(response.data.user);
  };

  const register = async (name: string, email: string, password: string) => {
    await authApi.post("/auth/register", { name, email, password });
    await login(email, password);
  };

  return (
    <AuthContext.Provider value={{ user, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside <AuthProvider>");
  return context;
}

export const isStaff = (user: User | null) =>
  user?.role === "admin" || user?.role === "staff";
