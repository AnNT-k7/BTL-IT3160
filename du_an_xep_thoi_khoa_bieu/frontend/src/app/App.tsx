import { useEffect, useRef } from 'react';
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router';
import { NoticeBar, JobPanel } from '../components/common';
import { t } from '../copy/t';
import { DataPage } from '../pages/DataPage';
import { RepairPage } from '../pages/RepairPage';
import { ResultsPage } from '../pages/ResultsPage';
import { SetupPage } from '../pages/SetupPage';
import { useStore } from './store';
import { WorkflowNav, WorkspaceSummary } from '../components/workflow';

/** On every route change start at the top and move focus to the page heading, so a
 * forward step never opens mid-page and screen readers announce the new screen. */
function useRouteFocus(workspaceId?: string) {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
    const frame = window.requestAnimationFrame(() => {
      document.querySelector<HTMLElement>('main .page-title')?.focus({ preventScroll: true });
    });
    return () => window.cancelAnimationFrame(frame);
  }, [pathname, workspaceId]);
}

function Shell() {
  const { state, setNotice, newWorkspace } = useStore();
  const workspace = state.workspace;
  const navigate = useNavigate();
  const previousWorkspace = useRef<string | null>(null);
  useRouteFocus(workspace?.id);
  useEffect(() => {
    if (!workspace) return;
    if (previousWorkspace.current && previousWorkspace.current !== workspace.id) navigate('/data', { replace: true });
    previousWorkspace.current = workspace.id;
  }, [workspace?.id, navigate]);
  if (state.phase === 'loading' && !workspace) {
    return <main className="center" role="status">{t('web.workspace.loading')}</main>;
  }
  if (state.phase === 'offline' && !workspace) {
    return (
      <main className="center">
        <p role="alert">{t('web.workspace.offline')}</p>
        <button type="button" onClick={() => window.location.reload()}>{t('web.workspace.retry')}</button>
      </main>
    );
  }
  if (!workspace) return null;
  const repair = workspace.mode === 'repair';
  return (
    <div className="app">
      <a className="skip-link" href="#workspace-main">{t('screen.flow.skip')}</a>
      <header className="top">
        <div className="brand"><span className="brand-mark" aria-hidden="true">▦</span>
          <div><strong>{t('screen.flow.brand')}</strong><span>{t('app.title')}</span></div></div>
        <button type="button" className="secondary" onClick={() => {
          if (window.confirm(t('web.workspace.new_confirm'))) void newWorkspace();
        }}>{t('web.workspace.new')}</button>
      </header>
      <WorkflowNav />
      <WorkspaceSummary />
      <NoticeBar notice={state.notice} onClose={() => setNotice(null)} />
      <JobPanel />
      <main id="workspace-main" tabIndex={-1}>
        <Routes>
          <Route path="/" element={<Navigate to="/data" replace />} />
          <Route path="/data" element={<DataPage />} />
          <Route path="/setup" element={repair ? <Navigate to="/repair" replace /> : <SetupPage />} />
          <Route path="/results" element={<ResultsPage />} />
          <Route path="/repair" element={repair ? <RepairPage /> : <Navigate to="/data" replace />} />
          <Route path="*" element={<Navigate to="/data" replace />} />
        </Routes>
      </main>
      <footer className="app-footer">
        <span>{t('app.provenance')}</span>
        <details><summary>{t('screen.flow.session_details')}</summary>
          <p>{t('web.workspace.policy')}</p><p>{t('web.workspace.storage')}</p>
        </details>
      </footer>
    </div>
  );
}

export function App() {
  return <Shell />;
}
