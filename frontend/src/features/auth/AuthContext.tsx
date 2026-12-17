import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { STATIC_DEMO_USERS, type StaticDemoUserRecord } from "../../lib/staticDemoData";
import type { AuthLoginPayload, AuthRegisterPayload, UserOut } from "../../lib/types";

const STORAGE_USER_KEY = "mediciti_auth_user";
const STORAGE_CUSTOM_USERS_KEY = "mediciti_demo_registered_users";

interface AuthContextValue {
  user: UserOut | null;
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

function readRegisteredUsers(): StaticDemoUserRecord[] {
  try {
    const raw = localStorage.getItem(STORAGE_CUSTOM_USERS_KEY);
    return raw ? (JSON.parse(raw) as StaticDemoUserRecord[]) : [];
  } catch {
    return [];
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserOut | null>(() => readStoredUser());

  const persistUser = useCallback((nextUser: UserOut) => {
    sessionStorage.setItem(STORAGE_USER_KEY, JSON.stringify(nextUser));
    setUser(nextUser);
  }, []);

  const login = useCallback(
    async (payload: AuthLoginPayload): Promise<UserOut> => {
      const ident = payload.identifier.trim().toLowerCase();
      const allUsers = [...STATIC_DEMO_USERS, ...readRegisteredUsers()];
      const matched = allUsers.find(
        (rec) =>
          rec.user.username.toLowerCase() === ident ||
          rec.user.email.toLowerCase() === ident
      );

      if (!matched || matched.password !== payload.password) {
        throw new Error("Invalid username/email or password.");
      }

      if (
        payload.expected_user_type &&
        matched.user.user_type !== payload.expected_user_type
      ) {
        throw new Error(
          `Account '${matched.user.username}' belongs to role '${matched.user.user_type}', not '${payload.expected_user_type}'.`
        );
      }

      persistUser(matched.user);
      return matched.user;
    },
    [persistUser]
  );

  const register = useCallback(
    async (payload: AuthRegisterPayload): Promise<UserOut> => {
      const username = payload.username.trim().toLowerCase();
      const email = payload.email.trim().toLowerCase();
      if (!email.includes("@")) {
        throw new Error("Please enter a valid email address.");
      }

      const customUsers = readRegisteredUsers();
      const allUsers = [...STATIC_DEMO_USERS, ...customUsers];
      const duplicate = allUsers.some(
        (rec) =>
          rec.user.username.toLowerCase() === username ||
          rec.user.email.toLowerCase() === email
      );
      if (duplicate) {
        throw new Error("An account with this username or email already exists.");
      }

      const nextIndex = allUsers.length + 1;
      const newUser: UserOut = {
        id: nextIndex,
        user_code: `USR-${String(nextIndex).padStart(4, "0")}`,
        name: payload.name.trim(),
        username,
        email,
        user_type: payload.user_type,
        doctor_id: null,
        doctor_code: null,
        doctor_name: null,
        department_id: null,
        department_name: null,
        patient_id: payload.user_type === "customer" ? nextIndex : null,
        patient_code:
          payload.user_type === "customer"
            ? `PAT-${String(nextIndex).padStart(4, "0")}`
            : null,
        is_active: true,
      };

      const nextCustom: StaticDemoUserRecord[] = [
        ...customUsers,
        { user: newUser, password: payload.password },
      ];
      localStorage.setItem(STORAGE_CUSTOM_USERS_KEY, JSON.stringify(nextCustom));
      persistUser(newUser);
      return newUser;
    },
    [persistUser]
  );

  const logout = useCallback(() => {
    sessionStorage.removeItem(STORAGE_USER_KEY);
    setUser(null);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({ user, isLoading: false, login, register, logout }),
    [user, login, register, logout]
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
