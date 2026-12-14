import type { ReactNode } from 'react';
import { Link, NavLink, useLocation } from 'react-router';
import { useStore } from '../app/store';
import { workflow } from '../app/workflow';
import { t } from '../copy/t';

export function PageHeading({ title, description, step }: { title: string; description: string; step: number }) {
  return (
    <header className="page-heading">
      <p className="eyebrow">{t('screen.flow.step_of', { step })}</p>
      <h1 className="page-title" tabIndex={-1}>{title}</h1>
      <p className="page-description">{description}</p>
    </header>
  );
}

export function WorkflowNav() {
  const { state } = useStore();
  const w = state.workspace!;
  const flow = workflow(state);
  const { pathname } = useLocation();
  const steps = [
    { path: '/data', label: t('nav.data'), help: t('screen.flow.step.data'), enabled: true },
    { path: flow.preparePath, label: t(w.mode === 'repair' ? 'nav.repair' : 'nav.setup'),
      help: t(flow.ready ? `screen.flow.step.${w.mode}` : 'screen.flow.need_data'), enabled: flow.ready },
    { path: '/results', label: t('nav.results'), help: t(flow.hasResult || flow.active ? 'screen.flow.step.results' : 'screen.flow.need_run'),
      enabled: flow.hasResult || flow.active },
  ];
  const current = steps.findIndex((s) => s.path === pathname);
  return (
    <nav className="steps" aria-label={t('nav.label')}>
      <ol>
        {steps.map((step, index) => (
          <li key={step.path} className={index < current && step.enabled ? 'completed' : ''}>
            <NavLink to={step.path} aria-label={step.label} aria-disabled={!step.enabled || undefined}
              onClick={(e) => { if (!step.enabled) e.preventDefault(); }}>
              <span className="step-number" aria-hidden="true">{index < current && step.enabled ? '✓' : index + 1}</span>
              <span className="step-copy"><strong>{step.label}</strong><small>{step.help}</small></span>
            </NavLink>
          </li>
        ))}
      </ol>
    </nav>
  );
}

export function WorkspaceSummary() {
  const { state } = useStore();
  const w = state.workspace!;
  const flow = workflow(state);
  const summary = w.data.summary;
  return (
    <div className="workspace-summary">
      <span className={`status-tag status-${flow.status}`}><i aria-hidden="true" />{t(`screen.flow.status.${flow.status}`)}</span>
      <span className="task-tag">{t(`task.${w.mode}`)}</span>
      <span className="summary-data">{summary && flow.ready
        ? t('screen.flow.dataset_summary', { sessions: summary.sessions, rooms: summary.rooms, groups: summary.groups })
        : t('screen.flow.dataset_empty')}</span>
    </div>
  );
}

export function PreparationSummary({ items, children, pending }: {
  items: { label: string; value: string; ok?: boolean }[]; children: ReactNode; pending: boolean;
}) {
  return (
    <aside className={`card run-card ${pending ? 'has-pending' : ''}`} aria-label={t('screen.flow.review')}>
      <span className="eyebrow">{t('screen.flow.review')}</span>
      <dl className="review-list">
        {items.map((item) => <div key={item.label}><dt>{item.label}</dt><dd className={item.ok === false ? 'warning' : ''}>{item.value}</dd></div>)}
      </dl>
      {children}
    </aside>
  );
}

export function BackToData() {
  return <Link className="back-link" to="/data">← {t('screen.flow.back_data')}</Link>;
}
