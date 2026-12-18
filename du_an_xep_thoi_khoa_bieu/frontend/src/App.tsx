import { useEffect, useState } from 'react';
import { api, type Dataset, type RunOptions, type Weights } from './api';
import { ConstraintsStep } from './ConstraintsStep';
import { DataStep } from './DataStep';
import { defaultForm, type ConstraintForm, type Scope } from './logic';
import { ResultsStep } from './ResultsStep';

// Hash routes keep the browser's back button and reload working without a router:
//   #/              data       #/d/<dataset>    constraints       #/d/<dataset>/j/<job>   results
type Route = { step: 'data' } | { step: 'constraints'; dataset: string } | { step: 'results'; dataset: string; job: string };

export function parseRoute(hash: string): Route {
  const parts = hash.replace(/^#\/?/, '').split('/').filter(Boolean).map(decodeURIComponent);
  if (parts[0] === 'd' && parts[1] && parts[2] === 'j' && parts[3]) return { step: 'results', dataset: parts[1], job: parts[3] };
  if (parts[0] === 'd' && parts[1]) return { step: 'constraints', dataset: parts[1] };
  return { step: 'data' };
}

function go(hash: string) {
  window.location.hash = hash;
}

export function App() {
  const [route, setRoute] = useState<Route>(() => parseRoute(window.location.hash));
  const [dataset, setDataset] = useState<Dataset | null>(null);
  const [expired, setExpired] = useState(false);
  const [form, setForm] = useState<ConstraintForm | null>(null);
  const [options, setOptions] = useState<RunOptions>({ time_limit: 5, pool_size: 10, seed: 0, runs: 1 });
  const [weights, setWeights] = useState<Weights | null>(null);
  const [scope, setScope] = useState<Scope>({ courses: [], groups: [], teachers: [] });

  useEffect(() => {
    const onHash = () => setRoute(parseRoute(window.location.hash));
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  function adopt(next: Dataset) {
    setDataset(next);
    setForm(defaultForm(next));
    setWeights(next.defaults.weights);
    setScope({ courses: next.dims.courses.map((c) => c.id), groups: next.dims.groups, teachers: next.dims.teachers });
    setOptions((o) => ({ ...o, time_limit: Math.min(Math.max(1, Math.round(next.defaults.time_limit)), next.limits.time_limit_max) }));
    setExpired(false);
  }

  const wanted = route.step === 'data' ? null : route.dataset;
  useEffect(() => {
    if (wanted && dataset?.id !== wanted) {
      api.dataset(wanted).then(adopt).catch(() => { setExpired(true); go('#/'); });
    }
  }, [wanted]); // eslint-disable-line react-hooks/exhaustive-deps

  const step = route.step;
  return (
    <div className="app">
      <header className="top no-print">
        <h1>Xếp thời khóa biểu</h1>
        <ol className="steps" aria-label="Các bước">
          <li className={step === 'data' ? 'current' : ''}><a href="#/">1. Dữ liệu</a></li>
          <li className={step === 'constraints' ? 'current' : ''}>{dataset ? <a href={`#/d/${dataset.id}`}>2. Ràng buộc</a> : '2. Ràng buộc'}</li>
          <li className={step === 'results' ? 'current' : ''}>3. Kết quả</li>
        </ol>
      </header>
      <main>
        {expired && step === 'data' && <p className="alert">Dữ liệu trước đó đã hết hạn (lưu tạm 2 giờ). Hãy nạp lại.</p>}
        {step === 'data' && <DataStep dataset={dataset} onLoaded={(d) => { adopt(d); }} onNext={() => dataset && go(`#/d/${dataset.id}`)} />}
        {step === 'constraints' && dataset?.id === route.dataset && form && (
          <ConstraintsStep dataset={dataset} form={form} setForm={setForm} options={options} setOptions={setOptions}
            weights={weights} setWeights={setWeights} scope={scope} setScope={setScope} onBack={() => go('#/')}
            onStarted={(job) => go(`#/d/${dataset.id}/j/${job.id}`)} />
        )}
        {step === 'results' && dataset?.id === route.dataset && (
          <ResultsStep dataset={dataset} jobId={route.job} onEdit={() => go(`#/d/${dataset.id}`)} />
        )}
      </main>
    </div>
  );
}
