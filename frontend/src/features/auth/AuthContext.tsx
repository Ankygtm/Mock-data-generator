import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { hospitalApi } from "../../lib/api";
import type { AuthLoginPayload, AuthRegisterPayload, UserOut } from "../../lib/types";

const STORAGE_TOKEN_KEY = "mediciti_auth_token";
const STORAGE_USER_KEY = "mediciti_auth_user";

interface AuthContextValue {
  user: UserOut | null;
  token: string | null;
  isLoading: boolean;
  login: (payload: AuthLoginPayload) => Promise<UserOut>;
  register: (payload: AuthRegisterPayload) => Promise<UserOut>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function readStoredUser(): UserOut | null {
  try {
    const raw = sessionStorage.getItem(STORAGE_USER_KEY);
    return raw ? (JSON.parse(raw) as UserOut) : null;
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState<string | null>(() =>
    sessionStorage.getItem(STORAGE_TOKEN_KEY)
  );
  const [user, setUser] = useState<UserOut | null>(() => readStoredUser());
  const [isLoading, setIsLoading] = useState<boolean>(() => Boolean(token));

  useEffect(() => {
    if (!token) {
      setIsLoading(false);
      return;
    }
    let cancelled = false;
    hospitalApi
      .me(token)
      .then((freshUser) => {
        if (cancelled) return;
        setUser(freshUser);
        sessionStorage.setItem(STORAGE_USER_KEY, JSON.stringify(freshUser));
      })
      .catch(() => {
        if (cancelled) return;
        sessionStorage.removeItem(STORAGE_TOKEN_KEY);
        sessionStorage.removeItem(STORAGE_USER_KEY);
        setToken(null);
        setUser(null);
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [token]);

  const persistSession = useCallback((nextToken: string, nextUser: UserOut) => {
    sessionStorage.setItem(STORAGE_TOKEN_KEY, nextToken);
    sessionStorage.setItem(STORAGE_USER_KEY, JSON.stringify(nextUser));
    setToken(nextToken);
    setUser(nextUser);
  }, []);

  const login = useCallback(
    async (payload: AuthLoginPayload): Promise<UserOut> => {
      const res = await hospitalApi.login(payload);
      persistSession(res.access_token, res.user);
      return res.user;
    },
    [persistSession]
  );

  const register = useCallback(
    async (payload: AuthRegisterPayload): Promise<UserOut> => {
      const res = await hospitalApi.register(payload);
      persistSession(res.access_token, res.user);
      return res.user;
    },
    [persistSession]
  );

  const logout = useCallback(() => {
    sessionStorage.removeItem(STORAGE_TOKEN_KEY);
    sessionStorage.removeItem(STORAGE_USER_KEY);
    setToken(null);
    setUser(null);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({ user, token, isLoading, login, register, logout }),
    [user, token, isLoading, login, register, logout]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
