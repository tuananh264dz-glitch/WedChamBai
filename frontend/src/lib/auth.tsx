import { createContext, useContext, useMemo, useState, type ReactNode } from "react";
import { login as loginRequest } from "./api";

type AuthContextValue = {
  token: string | null;
  signIn: (password: string) => Promise<void>;
  signOut: () => void;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem("oj-token"));
  const value = useMemo<AuthContextValue>(() => ({
    token,
    async signIn(password) {
      const result = await loginRequest(password);
      localStorage.setItem("oj-token", result.access_token);
      setToken(result.access_token);
    },
    signOut() {
      localStorage.removeItem("oj-token");
      setToken(null);
    },
  }), [token]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
