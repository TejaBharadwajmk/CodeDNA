import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { ApiError, type ApiClientConfig, normalizeBaseUrl } from "../services/api";
import { fetchHealth } from "../services/audit";
import {
  fetchCurrentUser,
  loginUser,
  logoutUser,
  refreshAuthSession,
  registerUser,
} from "../services/auth";
import {
  createWorkspace as createWorkspaceApi,
  switchWorkspace as switchWorkspaceApi,
} from "../services/workspaces";
import type {
  AuthSessionResponse,
  UserProfile,
  WorkspaceSummary,
} from "../types/api";

export type BackendStatus = "checking" | "connected" | "disconnected";
export type EnvironmentName = "Local" | "Staging" | "Production";

interface AuthContextValue {
  baseUrl: string;
  setBaseUrl: (url: string) => void;
  user: UserProfile | null;
  workspaces: WorkspaceSummary[];
  activeWorkspaceId: string | null;
  activeWorkspace: WorkspaceSummary | null;
  csrfToken: string;
  isAuthenticated: boolean;
  isHydrating: boolean;
  authError: string | null;
  isVerifyingAuth: boolean;
  environment: EnvironmentName;
  setEnvironment: (env: EnvironmentName) => void;
  backendStatus: BackendStatus;
  backendService: string | null;
  checkHealth: () => Promise<boolean>;
  login: (email: string, password: string) => Promise<boolean>;
  register: (payload: {
    email: string;
    full_name: string;
    password: string;
    workspace_name?: string;
  }) => Promise<boolean>;
  logout: () => Promise<void>;
  switchWorkspace: (workspaceId: string) => Promise<void>;
  createWorkspace: (name: string) => Promise<WorkspaceSummary>;
  refreshSessionState: () => Promise<void>;
  apiConfig: ApiClientConfig;
}

const AuthContext = createContext<AuthContextValue | null>(null);

const DEFAULT_BASE_URL =
  import.meta.env.VITE_CODEDNA_API_URL ||
  (import.meta.env.PROD ? "/api" : "http://127.0.0.1:8000");

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [baseUrl, setBaseUrlState] = useState<string>(DEFAULT_BASE_URL);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [workspaces, setWorkspaces] = useState<WorkspaceSummary[]>([]);
  const [activeWorkspaceId, setActiveWorkspaceId] = useState<string | null>(null);
  const [csrfToken, setCsrfToken] = useState<string>("");
  const [isHydrating, setIsHydrating] = useState<boolean>(true);
  const [authError, setAuthError] = useState<string | null>(null);
  const [isVerifyingAuth, setIsVerifyingAuth] = useState<boolean>(false);
  const [environment, setEnvironment] = useState<EnvironmentName>("Local");
  const [backendStatus, setBackendStatus] = useState<BackendStatus>("checking");
  const [backendService, setBackendService] = useState<string | null>(null);

  const setBaseUrl = useCallback((url: string) => {
    setBaseUrlState(normalizeBaseUrl(url));
  }, []);

  const applySession = useCallback((session: AuthSessionResponse) => {
    setUser(session.user);
    setWorkspaces(session.workspaces);
    setActiveWorkspaceId(
      session.active_workspace_id || session.workspaces[0]?.id || null,
    );
    setCsrfToken(session.csrf_token || "");
    setAuthError(null);
  }, []);

  const clearSession = useCallback(() => {
    setUser(null);
    setWorkspaces([]);
    setActiveWorkspaceId(null);
    setCsrfToken("");
  }, []);

  const checkHealth = useCallback(async (): Promise<boolean> => {
    setBackendStatus((prev) => (prev === "connected" ? prev : "checking"));
    try {
      const health = await fetchHealth(baseUrl);
      if (health.status === "healthy") {
        setBackendStatus("connected");
        setBackendService(health.service || "CodeDNA Gateway");
        return true;
      }
      setBackendStatus("disconnected");
      return false;
    } catch {
      setBackendStatus("disconnected");
      return false;
    }
  }, [baseUrl]);

  const refreshSessionState = useCallback(async () => {
    try {
      const session = await fetchCurrentUser(baseUrl);
      applySession(session);
    } catch {
      try {
        const refreshed = await refreshAuthSession({ baseUrl, csrfToken });
        applySession(refreshed);
      } catch {
        clearSession();
      }
    }
  }, [baseUrl, csrfToken, applySession, clearSession]);

  useEffect(() => {
    void checkHealth();
    const timer = window.setInterval(() => {
      void checkHealth();
    }, 30000);
    return () => window.clearInterval(timer);
  }, [checkHealth]);

  useEffect(() => {
    let active = true;
    (async () => {
      setIsHydrating(true);
      await refreshSessionState();
      if (active) setIsHydrating(false);
    })();
    return () => {
      active = false;
    };
  }, [baseUrl]); // eslint-disable-line react-hooks/exhaustive-deps

  const login = useCallback(
    async (email: string, password: string): Promise<boolean> => {
      setIsVerifyingAuth(true);
      setAuthError(null);
      try {
        const session = await loginUser(baseUrl, { email, password });
        applySession(session);
        setBackendStatus("connected");
        return true;
      } catch (err) {
        clearSession();
        setAuthError(err instanceof ApiError ? err.message : "Login failed");
        return false;
      } finally {
        setIsVerifyingAuth(false);
      }
    },
    [baseUrl, applySession, clearSession],
  );

  const register = useCallback(
    async (payload: {
      email: string;
      full_name: string;
      password: string;
      workspace_name?: string;
    }): Promise<boolean> => {
      setIsVerifyingAuth(true);
      setAuthError(null);
      try {
        const session = await registerUser(baseUrl, payload);
        applySession(session);
        setBackendStatus("connected");
        return true;
      } catch (err) {
        clearSession();
        setAuthError(
          err instanceof ApiError ? err.message : "Registration failed",
        );
        return false;
      } finally {
        setIsVerifyingAuth(false);
      }
    },
    [baseUrl, applySession, clearSession],
  );

  const logout = useCallback(async () => {
    try {
      await logoutUser({ baseUrl, csrfToken });
    } catch {
      // Ignore network errors on logout
    }
    clearSession();
  }, [baseUrl, csrfToken, clearSession]);

  const switchWorkspace = useCallback(
    async (workspaceId: string) => {
      await switchWorkspaceApi(
        { baseUrl, workspaceId: activeWorkspaceId, csrfToken },
        workspaceId,
      );
      setActiveWorkspaceId(workspaceId);
    },
    [baseUrl, activeWorkspaceId, csrfToken],
  );

  const createWorkspace = useCallback(
    async (name: string): Promise<WorkspaceSummary> => {
      const ws = await createWorkspaceApi(
        { baseUrl, workspaceId: activeWorkspaceId, csrfToken },
        name,
      );
      setWorkspaces((prev) => [...prev, ws]);
      setActiveWorkspaceId(ws.id);
      return ws;
    },
    [baseUrl, activeWorkspaceId, csrfToken],
  );

  const activeWorkspace = useMemo(
    () => workspaces.find((w) => w.id === activeWorkspaceId) || null,
    [workspaces, activeWorkspaceId],
  );

  const apiConfig = useMemo<ApiClientConfig>(
    () => ({
      baseUrl,
      workspaceId: activeWorkspaceId,
      csrfToken,
    }),
    [baseUrl, activeWorkspaceId, csrfToken],
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      baseUrl,
      setBaseUrl,
      user,
      workspaces,
      activeWorkspaceId,
      activeWorkspace,
      csrfToken,
      isAuthenticated: Boolean(user),
      isHydrating,
      authError,
      isVerifyingAuth,
      environment,
      setEnvironment,
      backendStatus,
      backendService,
      checkHealth,
      login,
      register,
      logout,
      switchWorkspace,
      createWorkspace,
      refreshSessionState,
      apiConfig,
    }),
    [
      baseUrl,
      setBaseUrl,
      user,
      workspaces,
      activeWorkspaceId,
      activeWorkspace,
      csrfToken,
      isHydrating,
      authError,
      isVerifyingAuth,
      environment,
      backendStatus,
      backendService,
      checkHealth,
      login,
      register,
      logout,
      switchWorkspace,
      createWorkspace,
      refreshSessionState,
      apiConfig,
    ],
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
