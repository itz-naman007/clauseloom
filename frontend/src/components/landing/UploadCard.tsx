import { useState, type ChangeEvent, type DragEvent } from 'react';
import {
  ArrowRight,
  ArrowUpRight,
  BriefcaseBusiness,
  Camera,
  ChevronDown,
  FileText,
  House,
  Upload,
} from 'lucide-react';
import { fmt } from '../../lib/types';
import type { Dict, Lang, SampleKind } from '../../lib/i18n';

type Props = {
  t: Dict;
  file: File | null;
  maxMb: number;
  kind: string;
  onKind: (kind: string) => void;
  lang: Lang;
  onLang: (lang: Lang) => void;
  redact: boolean;
  redactRequired: boolean;
  onRedact: (value: boolean) => void;
  busy: boolean;
  onFile: (file: File) => void;
  onAnalyze: () => void;
  onSample: (kind: SampleKind) => void;
};

export default function UploadCard({
  t,
  file,
  maxMb,
  kind,
  onKind,
  lang,
  onLang,
  redact,
  redactRequired,
  onRedact,
  busy,
  onFile,
  onAnalyze,
  onSample,
}: Props) {
  const [drag, setDrag] = useState(false);
  // Clearing the input lets the user pick the same file again after an error.
  function picked(e: ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0];
    e.target.value = '';
    if (f) onFile(f);
  }
  function dropped(e: DragEvent<HTMLLabelElement>) {
    e.preventDefault();
    setDrag(false);
    if (e.dataTransfer.files[0]) onFile(e.dataTransfer.files[0]);
  }
  return (
    <div className="upload-card card" id="upload">
      <div className="card-top">
        <span className="step-pill">01</span>
        <div>
          <h2>{t.cardTitle}</h2>
          <p>{t.cardText}</p>
        </div>
      </div>
      <label
        className={`dropzone ${drag ? 'dragging' : ''}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDrag(false);
        }}
        onDrop={dropped}
      >
        <input id="upload-input" type="file" accept=".pdf,.docx,.txt,.png,.jpg,.jpeg" onChange={picked} />
        <span className="icon-tile lg">{file ? <FileText size={27} /> : <Upload size={27} />}</span>
        <strong>{file ? file.name : t.upload}</strong>
        <span className="dropzone-action">
          {file ? `${(file.size / 1024).toFixed(1)} KB · ${t.chooseAnother}` : t.browse}
        </span>
        <small>
          {t.formats} · {fmt(t.maxSize, { n: maxMb })}
        </small>
      </label>
      <label className="camera">
        <Camera size={14} />
        {t.camera}
        <input type="file" accept="image/*" capture="environment" onChange={picked} />
      </label>
      <div className="form-row">
        <label>
          {t.type}
          <span className="select-wrap">
            <select value={kind} onChange={(e) => onKind(e.target.value)}>
              <option value="auto">{t.auto}</option>
              <option value="rental">{t.rental}</option>
              <option value="freelance">{t.freelance}</option>
            </select>
            <ChevronDown size={15} />
          </span>
        </label>
        <label>
          {t.language}
          <span className="select-wrap">
            <select value={lang} onChange={(e) => onLang(e.target.value as Lang)}>
              <option value="en">English</option>
              <option value="hi">हिन्दी</option>
            </select>
            <ChevronDown size={15} />
          </span>
        </label>
      </div>
      <label className="checkbox">
        <input
          type="checkbox"
          checked={redact || redactRequired}
          disabled={redactRequired}
          onChange={(e) => onRedact(e.target.checked)}
        />
        {redactRequired ? t.redactRequired : t.redact}
      </label>
      <button className="primary full" disabled={!file || busy} onClick={onAnalyze}>
        {t.analyze}
        <ArrowRight size={18} />
      </button>
      <div className="divider">
        <span>{t.sample}</span>
      </div>
      <div className="sample-buttons">
        <button disabled={busy} onClick={() => onSample('rental')}>
          <House size={17} />
          {t.rental}
          <ArrowUpRight size={14} />
        </button>
        <button disabled={busy} onClick={() => onSample('freelance')}>
          <BriefcaseBusiness size={17} />
          {t.freelance}
          <ArrowUpRight size={14} />
        </button>
      </div>
      <p className="sample-note">{t.sampleLabel}</p>
    </div>
  );
}
