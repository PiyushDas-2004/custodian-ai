"use client";

import {
  Activity,
  ArrowRight,
  Bell,
  BookOpen,
  ChevronDown,
  CircleHelp,
  ClipboardCheck,
  FileCheck2,
  Fingerprint,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Network,
  PanelLeftClose,
  ScanSearch,
  ShieldCheck,
  Sun,
  UploadCloud,
  Users,
  WalletCards,
  X,
} from "lucide-react";
import {
  useMutation,
  useQuery,
  useQueryClient,
  QueryClient,
  QueryClientProvider,
} from "@tanstack/react-query";
import Keycloak from "keycloak-js";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import {
  api,
  ApiError,
  Health,
  Overview,
  post,
  Role,
  roleLabels,
  roles,
  Session,
} from "@/lib/api";
import { Dashboard } from "./dashboard";
import { InvoiceDrawer, InvoiceList, UploadDialog } from "./invoices";
import { RecordPage } from "./records";
import { Badge, ErrorMessage, Loading, Toast } from "./ui";

const groups = [
  {
    name: "Workspace",
    links: [
      { id: "overview", name: "Overview", icon: LayoutDashboard },
      { id: "invoices", name: "Invoices", icon: FileCheck2 },
      { id: "approvals", name: "Approvals", icon: ClipboardCheck },
      { id: "fraud", name: "Fraud reviews", icon: ScanSearch },
    ],
  },
  {
    name: "Governance",
    links: [
      { id: "agents", name: "Agent activity", icon: Network },
      { id: "governance", name: "Governance", icon: ShieldCheck },
      { id: "policies", name: "Knowledge base", icon: BookOpen },
      { id: "monitoring", name: "Monitoring", icon: Activity },
    ],
  },
  {
    name: "Records",
    links: [
      { id: "vendors", name: "Vendors", icon: Users },
      { id: "payments", name: "Sandbox ledger", icon: WalletCards },
      { id: "audit", name: "Audit trail", icon: Fingerprint },
    ],
  },
] as const;

type Screen = (typeof groups)[number]["links"][number]["id"] | "notifications";
const titles: Record<Screen, string> = {
  overview: "Overview",
  invoices: "Invoice centre",
  approvals: "Approval queue",
  fraud: "Fraud investigations",
  agents: "Agent activity",
  governance: "Governance centre",
  policies: "Policy knowledge base",
  monitoring: "System monitoring",
  vendors: "Vendors",
  payments: "Sandbox ledger",
  audit: "Audit trail",
  notifications: "Notifications",
};
const sessionKey = "custodian-console-session";
const sessionChange = "custodian-session-change";
const themeKey = "custodian-theme";
const themeChange = "custodian-theme-change";

function listenTheme(listener: () => void) {
  window.addEventListener(themeChange, listener);
  window.addEventListener("storage", listener);
  return () => {
    window.removeEventListener(themeChange, listener);
    window.removeEventListener("storage", listener);
  };
}

function readTheme() {
  return localStorage.getItem(themeKey) === "dark" ? "dark" : "light";
}

function listenSession(listener: () => void) {
  window.addEventListener(sessionChange, listener);
  return () => window.removeEventListener(sessionChange, listener);
}

function listenHash(listener: () => void) {
  window.addEventListener("hashchange", listener);
  return () => window.removeEventListener("hashchange", listener);
}

function readSession() {
  return sessionStorage.getItem(sessionKey) ?? "";
}

function getScreen() {
  const hash = window.location.hash.slice(1);
  return Object.hasOwn(titles, hash) ? (hash as Screen) : "overview";
}

function parseSession(value: string): Session | null {
  try {
    const data: Session = JSON.parse(value);
    return typeof data.token === "string" &&
      typeof data.tenant === "string" &&
      typeof data.subject === "string" &&
      roles.includes(data.role)
      ? data
      : null;
  } catch {
    return null;
  }
}

function Brand() {
  return (
    <div className="brand">
      <span className="brand-mark">
        <ShieldCheck size={22} strokeWidth={2.15} />
      </span>
      <div>
        <strong>Custodian AI</strong>
        <small>FINANCIAL OPERATIONS</small>
      </div>
    </div>
  );
}

type KeycloakConfig = { mode: "keycloak"; issuer: string; clientId: string };
type AuthConfig = { mode: "demo" } | KeycloakConfig;

function Login({
  identity,
}: {
  identity?: { signIn: () => void; error: Error | null };
}) {
  const [role, setRole] = useState<Role>("operator");
  const login = useMutation({
    mutationFn: () => api<Session>("/auth/demo", undefined, post({ role })),
    onSuccess: (session) => {
      sessionStorage.setItem(sessionKey, JSON.stringify(session));
      window.dispatchEvent(new Event(sessionChange));
    },
  });
  const health = useQuery({
    queryKey: ["health"],
    queryFn: () => api<Health>("/health"),
    retry: false,
  });
  return (
    <div className="login-screen">
      <div className="login-story">
        <Brand />
        <div className="login-copy">
          <span className="eyebrow">
            <span /> GOVERNED ACCOUNTS PAYABLE
          </span>
          <h1>
            Every invoice.
            <br />
            Every decision.
            <br />
            <em>On record.</em>
          </h1>
          <p>
            Process synthetic invoices, review policy and fraud evidence, and
            reconcile authorized payments in one workspace.
          </p>
        </div>
        <div className="login-fine">
          <ShieldCheck size={16} /> Synthetic data · Sandbox ledger
        </div>
      </div>
      <main className="login-main">
        <div className="login-form">
          <span className="login-form-icon">
            <Fingerprint size={24} />
          </span>
          <h2>Open the workspace</h2>
          {identity ? (
            <>
              <p>Sign in with your Custodian AI account.</p>
              <button className="button primary" onClick={identity.signIn}>
                Sign in with Keycloak <ArrowRight size={17} />
              </button>
              <ErrorMessage error={identity.error} />
            </>
          ) : (
            <>
              <p>
                Choose a demo role to see its permissions and responsibilities.
              </p>
              <form
                onSubmit={(event) => {
                  event.preventDefault();
                  login.mutate();
                }}
              >
                <label htmlFor="demo-role">Demo role</label>
                <select
                  id="demo-role"
                  value={role}
                  onChange={(event) => setRole(event.target.value as Role)}
                >
                  {roles.map((item) => (
                    <option value={item} key={item}>
                      {roleLabels[item]}
                    </option>
                  ))}
                </select>
                <button
                  className="button primary"
                  disabled={login.isPending}
                  type="submit"
                >
                  {login.isPending ? "Connecting…" : "Enter sandbox"}{" "}
                  <ArrowRight size={17} />
                </button>
              </form>
              <ErrorMessage error={login.error} />
            </>
          )}
          <p className="connection">
            <span className={health.isSuccess ? "online-dot" : "waiting-dot"} />
            {health.isSuccess
              ? "Operations API connected"
              : health.isError
                ? "Operations API unavailable"
                : "Checking API connection"}
          </p>
        </div>
      </main>
    </div>
  );
}

function ThemeToggle() {
  const theme = useSyncExternalStore(listenTheme, readTheme, () => "light");
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);
  return (
    <button
      className="icon-button"
      title="Toggle colour theme"
      aria-label="Toggle colour theme"
      onClick={() => {
        localStorage.setItem(themeKey, theme === "dark" ? "light" : "dark");
        window.dispatchEvent(new Event(themeChange));
      }}
    >
      {theme === "dark" ? <Sun size={19} /> : <Moon size={19} />}
    </button>
  );
}

function Workbench({
  session,
  onLogout,
  enterprise = false,
}: {
  session: Session;
  onLogout: () => void;
  enterprise?: boolean;
}) {
  const screen = useSyncExternalStore(
    listenHash,
    getScreen,
    () => "overview" as const,
  );
  const queryClient = useQueryClient();
  const [menu, setMenu] = useState(false);
  const [compact, setCompact] = useState(false);
  const [upload, setUpload] = useState(false);
  const [invoice, setInvoice] = useState<string | null>(null);
  const [toast, setToast] = useState("");
  const [userMenu, setUserMenu] = useState(false);

  const overview = useQuery({
    queryKey: ["overview"],
    queryFn: () => api<Overview>("/overview", session.token),
    refetchInterval: 4000,
    retry: false,
  });

  useEffect(() => {
    if (overview.error instanceof ApiError && overview.error.status === 401)
      onLogout();
  }, [overview.error, onLogout]);

  useEffect(() => {
    if (!toast) return;
    const timeout = setTimeout(() => setToast(""), 4500);
    return () => clearTimeout(timeout);
  }, [toast]);

  function updated(message: string) {
    setToast(message);
    void queryClient.invalidateQueries();
  }

  const canUpload = session.role === "operator";
  const pending = overview.data?.counts.awaiting_approval ?? 0;
  const notices = overview.data?.notifications_count ?? 0;
  const stopped = overview.data?.stopped;
  const nav = (next: Screen) => {
    window.location.hash = next;
    setMenu(false);
  };
  return (
    <div className={compact ? "app-shell compact" : "app-shell"}>
      <a
        href="#main-content"
        className="skip-link"
        onClick={(event) => {
          event.preventDefault();
          document.getElementById("main-content")?.focus();
        }}
      >
        Skip to workspace
      </a>
      {menu && (
        <button
          type="button"
          className="mobile-scrim"
          aria-label="Close navigation"
          onClick={() => setMenu(false)}
        />
      )}
      <aside className={menu ? "side open" : "side"}>
        <div className="side-brand">
          <Brand />
          <button
            className="icon-button desktop-only"
            title={compact ? "Expand sidebar" : "Collapse sidebar"}
            aria-label={compact ? "Expand sidebar" : "Collapse sidebar"}
            onClick={() => setCompact(!compact)}
          >
            <PanelLeftClose size={17} />
          </button>
          <button
            className="icon-button mobile-only"
            aria-label="Close navigation"
            onClick={() => setMenu(false)}
          >
            <X size={19} />
          </button>
        </div>
        <a
          className="workspace"
          href="#overview"
          onClick={() => setMenu(false)}
        >
          <span className="workspace-mark">AP</span>
          <div>
            <strong>Accounts Payable</strong>
            <small>{session.tenant}</small>
          </div>
          <ChevronDown size={14} />
        </a>
        <nav className="side-nav" aria-label="Workspace">
          {groups.map((group) => (
            <div className="nav-group" key={group.name}>
              <h2>{group.name}</h2>
              {group.links.map(({ id, name, icon: Icon }) => (
                <a
                  key={id}
                  href={"#" + id}
                  aria-current={screen === id ? "page" : undefined}
                  title={compact ? name : undefined}
                  onClick={() => setMenu(false)}
                >
                  <Icon size={17} strokeWidth={1.7} />
                  <span>{name}</span>
                  {id === "approvals" && pending > 0 && (
                    <small>{pending}</small>
                  )}
                </a>
              ))}
            </div>
          ))}
        </nav>
        <div className="side-footer">
          <ShieldCheck size={17} />
          <span>
            <strong>Sandbox environment</strong>
            <small>Synthetic financial data</small>
          </span>
        </div>
      </aside>

      <div className="workbench">
        <header className="topbar">
          <div className="breadcrumbs">
            <button
              className="icon-button mobile-only"
              aria-label="Open navigation"
              onClick={() => setMenu(true)}
            >
              <Menu size={22} />
            </button>
            <span>Workspace</span>
            <span aria-hidden="true">/</span>
            <strong>{titles[screen]}</strong>
          </div>
          <div className="top-actions">
            <span className="mode-pill">
              <span className={stopped ? "waiting-dot" : "online-dot"} />
              {stopped ? "Workflows stopped" : "Sandbox"}
            </span>
            <ThemeToggle />
            <button
              className="icon-button notification-button"
              aria-label="Notifications"
              title="Notifications"
              onClick={() => nav("notifications")}
            >
              <Bell size={19} />
              {notices > 0 && <span className="notice-dot" />}
            </button>
            <div className="account">
              <button
                className="avatar"
                aria-label="Account menu"
                aria-expanded={userMenu}
                onClick={() => setUserMenu(!userMenu)}
              >
                {roleLabels[session.role]
                  .split(" ")
                  .map((part) => part[0])
                  .slice(0, 2)
                  .join("")}
              </button>
              {userMenu && (
                <div className="account-menu">
                  <strong>{roleLabels[session.role]}</strong>
                  <small>{session.subject}</small>
                  <button className="button ghost" onClick={onLogout}>
                    <LogOut size={16} />{" "}
                    {enterprise ? "Sign out" : "Switch session"}
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>
        <main id="main-content" tabIndex={-1} className="content">
          {screen === "overview" ? (
            <>
              {overview.isPending && <Loading />}
              <ErrorMessage error={overview.error} />
              {overview.data && (
                <Dashboard
                  overview={overview.data}
                  session={session}
                  onInvoice={setInvoice}
                  onNavigate={nav}
                  canUpload={canUpload}
                  canSeed={canUpload && !enterprise}
                  onUpload={() => setUpload(true)}
                  onUpdated={updated}
                />
              )}
            </>
          ) : (
            <>
              <div className="page-heading">
                <div>
                  <div className="section-kicker">Accounts payable</div>
                  <h1>{titles[screen]}</h1>
                </div>
                {screen === "invoices" && canUpload && (
                  <button
                    className="button primary"
                    onClick={() => setUpload(true)}
                  >
                    <UploadCloud size={17} /> Upload invoices
                  </button>
                )}
              </div>
              {screen === "invoices" ||
              screen === "approvals" ||
              screen === "fraud" ? (
                <InvoiceList
                  key={screen}
                  session={session}
                  mode={screen}
                  onInvoice={setInvoice}
                />
              ) : (
                <RecordPage
                  key={screen}
                  screen={screen}
                  session={session}
                  overview={overview.data}
                  onUpdated={updated}
                  onInvoice={setInvoice}
                />
              )}
            </>
          )}
          <footer className="workspace-footer">
            <span>
              <CircleHelp size={15} /> Synthetic accounts payable sandbox
            </span>
            {overview.data && <Badge value={overview.data.mode} />}
          </footer>
        </main>
      </div>
      {upload && (
        <UploadDialog
          session={session}
          onClose={() => setUpload(false)}
          onUpdated={updated}
        />
      )}
      {invoice && (
        <InvoiceDrawer
          id={invoice}
          session={session}
          onClose={() => setInvoice(null)}
          onUpdated={updated}
        />
      )}
      {toast && <Toast message={toast} />}
    </div>
  );
}

function DemoSession() {
  const queryClient = useQueryClient();
  const value = useSyncExternalStore(listenSession, readSession, () => "");
  const session = parseSession(value);

  function logout() {
    sessionStorage.removeItem(sessionKey);
    queryClient.clear();
    window.dispatchEvent(new Event(sessionChange));
  }

  return session ? (
    <Workbench session={session} onLogout={logout} />
  ) : (
    <Login />
  );
}

function KeycloakSession({ config }: { config: KeycloakConfig }) {
  const queries = useQueryClient();
  const adapter = useRef<{ client: Keycloak; ready: Promise<boolean> } | null>(
    null,
  );
  const [session, setSession] = useState<Session | null>(null);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  useEffect(() => {
    let active = true;
    let refresh: ReturnType<typeof setInterval> | undefined;
    const returnTo = window.location.origin + "/";

    async function initialize() {
      const realmPath = config.issuer.lastIndexOf("/realms/");
      if (realmPath < 0) throw new Error("Invalid Keycloak realm URL.");
      if (!adapter.current) {
        const client = new Keycloak({
          url: config.issuer.slice(0, realmPath),
          realm: config.issuer.slice(realmPath + "/realms/".length),
          clientId: config.clientId,
        });
        adapter.current = {
          client,
          ready: client.init({
            pkceMethod: "S256",
            checkLoginIframe: false,
            responseMode: "query",
            redirectUri: returnTo,
          }),
        };
      }
      const { client, ready: initialized } = adapter.current;
      const signedIn = await initialized;
      if (!active) return;
      if (signedIn) {
        await loadIdentity(client);
        if (active) {
          refresh = setInterval(() => {
            void client
              .updateToken(30)
              .then((renewed) => {
                if (renewed && active) return loadIdentity(client);
              })
              .catch(() => {
                if (active)
                  fail(
                    new Error("Your Keycloak session expired. Sign in again."),
                  );
              });
          }, 10_000);
        }
      }
      if (active) setReady(true);
    }

    async function loadIdentity(client: Keycloak) {
      const token = client.token;
      if (!token) throw new Error("Keycloak did not return an access token.");
      const identity = await api<Omit<Session, "token">>(
        "/auth/session",
        token,
      );
      if (active) setSession({ ...identity, token });
    }

    function fail(reason: unknown) {
      if (!active) return;
      clearInterval(refresh);
      queries.removeQueries({
        predicate: ({ queryKey }) => queryKey[0] !== "auth-config",
      });
      setSession(null);
      setReady(true);
      setError(
        reason instanceof Error
          ? reason
          : new Error("Keycloak sign-in failed."),
      );
    }

    void initialize().catch(fail);
    return () => {
      active = false;
      clearInterval(refresh);
    };
  }, [config, queries]);

  function redirect(action: "login" | "logout") {
    const current = adapter.current;
    if (!current) return;
    const options = { redirectUri: window.location.origin + "/" };
    void current.ready
      .then(() => current.client[action](options))
      .catch(() => {
        setError(
          new Error("Keycloak is unavailable. Reload the page and try again."),
        );
      });
  }

  if (!ready) return <Loading />;
  return session ? (
    <Workbench
      session={session}
      onLogout={() => redirect("logout")}
      enterprise
    />
  ) : (
    <Login identity={{ signIn: () => redirect("login"), error }} />
  );
}

function IdentityGate() {
  const auth = useQuery({
    queryKey: ["auth-config"],
    queryFn: () => api<AuthConfig>("/auth/config"),
    staleTime: Infinity,
  });
  if (auth.isError) return <ErrorMessage error={auth.error} />;
  if (!auth.data) return <Loading />;
  return auth.data.mode === "demo" ? (
    <DemoSession />
  ) : (
    <KeycloakSession config={auth.data} />
  );
}

export function Console() {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: { queries: { staleTime: 1500, retry: false } },
      }),
  );
  return (
    <QueryClientProvider client={queryClient}>
      <IdentityGate />
    </QueryClientProvider>
  );
}
