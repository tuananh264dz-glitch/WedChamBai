import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { login as loginRequest } from "./api";

type AuthContextValue = {
  token: string | null;
  signIn: (username: string, password: string) => Promise<void>;
  signOut: () => void;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() => localStorage.getItem("oj-token"));
  useEffect(() => {
    const expireSession = () => {
      localStorage.removeItem("oj-token");
      setToken(null);
    };
    window.addEventListener("pandacode-auth-expired", expireSession);
    return () => window.removeEventListener("pandacode-auth-expired", expireSession);
  }, []);
  const value = useMemo<AuthContextValue>(() => ({
    token,
    async signIn(username, password) {
      const result = await loginRequest(username, password);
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
