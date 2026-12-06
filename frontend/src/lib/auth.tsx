import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { confirmAccount, getAuthMe, login as loginRequest, loginGoogle, logout, registerAccount, resendAccountCode, type AuthUser } from "./api";

type AuthContextValue = {
  user: AuthUser | null;
  ready: boolean;
  signIn: (identifier: string, password: string) => Promise<void>;
  register: (email: string, username: string, password: string) => Promise<{ delivery: "email" | "development" }>;
  confirm: (email: string, code: string) => Promise<void>;
  resend: (email: string, username: string, password: string) => Promise<{ delivery: "email" | "development" }>;
  googleSignIn: (credential: string) => Promise<void>;
  refresh: () => Promise<void>;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    let active = true;
    void getAuthMe().then(value => { if (active) setUser(value); }).catch(() => { if (active) setUser(null); }).finally(() => { if (active) setReady(true); });
    const expireSession = () => setUser(null);
    window.addEventListener("pandacode-auth-expired", expireSession);
    return () => { active = false; window.removeEventListener("pandacode-auth-expired", expireSession); };
  }, []);
  const refreshUser = async () => setUser(await getAuthMe());
  const value = useMemo<AuthContextValue>(() => ({
    user, ready,
    async signIn(identifier, password) { await loginRequest(identifier, password); await refreshUser(); },
    async register(email, username, password) { return registerAccount(email, username, password); },
    async confirm(email, code) { await confirmAccount(email, code); await refreshUser(); },
    async resend(email, username, password) { return resendAccountCode(email, username, password); },
    async googleSignIn(credential) { await loginGoogle(credential); await refreshUser(); },
    refresh: refreshUser,
    async signOut() { try { await logout(); } finally { setUser(null); } },
  }), [user, ready]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
