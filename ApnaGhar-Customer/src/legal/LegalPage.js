import React, { useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { FiArrowUp, FiChevronDown, FiFileText, FiHeadphones, FiPrinter, FiSearch } from "react-icons/fi";
import { ORDER, pathFor, useFetch } from "./legalApi";
import { LANG_NAME, formatDate, useLegalText } from "./strings";
import "./legal.css";

// gives every section heading an id and returns the table of contents
const prepare = (html) => {
  const doc = new DOMParser().parseFromString(html || "", "text/html");
  const toc = [...doc.body.querySelectorAll("h1,h2,h3")].map((h, i) => {
    h.id = `section-${i + 1}`;
    return { id: h.id, text: h.textContent.trim(), level: Number(h.tagName[1]) };
  }).filter((x) => x.text);
  [...doc.body.querySelectorAll("table")].forEach((t) => {
    const wrap = doc.createElement("div");
    wrap.className = "lg-table";
    t.replaceWith(wrap);
    wrap.appendChild(t);
  });
  return { html: doc.body.innerHTML, toc };
};

const highlight = (root, term) => {
  const q = term.trim().toLowerCase();
  if (q.length < 2) return 0;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  let count = 0;
  nodes.forEach((node) => {
    const text = node.nodeValue;
    const low = text.toLowerCase();
    if (!low.includes(q)) return;
    const frag = document.createDocumentFragment();
    let from = 0;
    for (let i = low.indexOf(q); i >= 0; i = low.indexOf(q, from)) {
      frag.appendChild(document.createTextNode(text.slice(from, i)));
      const mark = document.createElement("mark");
      mark.textContent = text.slice(i, i + q.length);
      frag.appendChild(mark);
      from = i + q.length;
      count += 1;
    }
    frag.appendChild(document.createTextNode(text.slice(from)));
    node.parentNode.replaceChild(frag, node);
  });
  return count;
};

export const Hero = ({ title, crumb, children }) => {
  const { s } = useLegalText();
  return (
    <header className="lg-hero">
      <div className="lg-wrap">
        <nav className="lg-crumbs" aria-label="Breadcrumb"><Link to="/">{s("home")}</Link><span>›</span><Link to="/legal">{s("legal")}</Link><span>›</span><span aria-current="page">{crumb || title}</span></nav>
        <h1>{title}</h1>
        {children}
      </div>
    </header>
  );
};

export const BackToTop = () => {
  const { s } = useLegalText();
  const [show, setShow] = useState(false);
  useEffect(() => {
    const on = () => setShow(window.scrollY > 400);
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);
  return show ? <button type="button" className="lg-top" onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })} aria-label={s("top")} title={s("top")}><FiArrowUp /></button> : null;
};

export const SupportCard = () => {
  const { s } = useLegalText();
  return (
    <div className="lg-card lg-support"><FiHeadphones aria-hidden="true" /><span>{s("help")}</span><Link to="/contact" className="lg-btn">{s("support")}</Link></div>
  );
};

export const Related = ({ current }) => {
  const { s, lang } = useLegalText();
  const list = useFetch("legal/documents", { language: lang });
  const rows = (list.data?.documents || []).filter((d) => d.document_type !== current)
    .sort((a, b) => (ORDER.indexOf(a.document_type) + 1 || 99) - (ORDER.indexOf(b.document_type) + 1 || 99));
  if (!rows.length) return null;
  return (
    <div className="lg-card">
      <h2 className="lg-cardtitle">{s("related")}</h2>
      <ul className="lg-links">{rows.slice(0, 8).map((d) => <li key={d.document_type}><Link to={pathFor(d)}><FiFileText aria-hidden="true" />{d.title}</Link></li>)}</ul>
    </div>
  );
};

const Document = ({ doc }) => {
  const { s, lang } = useLegalText();
  const { html, toc } = useMemo(() => prepare(doc.content), [doc.content]);
  const body = useRef(null);
  const [term, setTerm] = useState("");
  const [count, setCount] = useState(0);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    body.current.innerHTML = html;                       // published HTML is sanitised by the server
    setCount(highlight(body.current, term));
  }, [html, term]);
  useEffect(() => {
    document.body.classList.add("lg-printable");
    return () => document.body.classList.remove("lg-printable");
  }, []);

  const go = (e, id) => {
    e.preventDefault();
    setOpen(false);
    body.current.querySelector(`#${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  return (
    <div className="lg-print">
      <Hero title={doc.title}>
        {doc.description && <p className="lg-sub">{doc.description}</p>}
        <dl className="lg-meta">
          <div><dt>{s("effective")}</dt><dd>{formatDate(doc.effective_date, lang)}</dd></div>
          <div><dt>{s("updated")}</dt><dd>{formatDate(doc.last_updated, lang)}</dd></div>
          <div><dt>{s("version")}</dt><dd data-testid="legal-version">{doc.version}</dd></div>
        </dl>
      </Hero>
      <div className="lg-wrap lg-grid">
        <aside className="lg-side">
          {toc.length > 0 && (
            <nav className="lg-card lg-toc" aria-label={s("contents")}>
              <button type="button" className="lg-tocbtn" aria-expanded={open} onClick={() => setOpen((o) => !o)}>{s("contents")}<FiChevronDown aria-hidden="true" /></button>
              <ol className={open ? "is-open" : ""}>{toc.map((t) => <li key={t.id} className={`lv${t.level}`}><a href={`#${t.id}`} onClick={(e) => go(e, t.id)}>{t.text}</a></li>)}</ol>
            </nav>
          )}
        </aside>
        <div className="lg-main">
          {doc.is_fallback && <p className="lg-notice" role="status">{s("fallback")} <b>{LANG_NAME[doc.language]}</b>.</p>}
          <div className="lg-tools">
            <label className="lg-search"><FiSearch aria-hidden="true" /><input type="search" value={term} placeholder={s("search")} aria-label={s("search")} onChange={(e) => setTerm(e.target.value)} /></label>
            {term.trim().length > 1 && <span aria-live="polite" className="lg-count">{count ? `${count} ${s("matches")}` : s("noMatches")}</span>}
            <button type="button" className="lg-btn ghost" onClick={() => window.print()}><FiPrinter aria-hidden="true" />{s("print")}</button>
          </div>
          <article className="lg-card lg-doc" lang={doc.language} ref={body} />
          <Related current={doc.document_type} />
          <SupportCard />
        </div>
      </div>
      <BackToTop />
    </div>
  );
};

export const Skeleton = () => <div className="lg-wrap lg-skel" aria-busy="true">{[40, 100, 92, 96, 70, 88].map((w, i) => <span key={i} style={{ width: `${w}%` }} />)}</div>;
export const Message = ({ title, text, children }) => (
  <div className="lg-wrap"><div className="lg-card lg-message"><FiFileText aria-hidden="true" /><h2>{title}</h2>{text && <p>{text}</p>}<div className="lg-actions">{children}</div></div></div>
);

/** A published legal document by type (fixed routes) or by slug (/legal/:slug). `Fallback` is shown while nothing is published. */
const LegalPage = ({ type, title, Fallback }) => {
  const { slug } = useParams();
  const { s, lang } = useLegalText();
  const state = useFetch("legal/document", type ? { type, language: lang } : { slug, language: lang });
  useEffect(() => window.scrollTo(0, 0), [type, slug]);
  const unpublished = state.error?.response?.status === 404;
  if (unpublished && Fallback) return <Fallback />;
  const heading = title ? s(title) : s("centre");
  return (
    <main className="lg-root" data-no-translate="true">
      {state.data ? <Document key={state.data.document.version_id} doc={state.data.document} /> : (
        <>
          <Hero title={heading} />
          {state.loading ? <Skeleton /> : unpublished ? (
            <Message title={s("unpublishedTitle")} text={s("unpublished")}><Link to="/contact" className="lg-btn">{s("support")}</Link></Message>
          ) : (
            <Message title={s("error")}><button type="button" className="lg-btn" onClick={state.reload}>{s("retry")}</button></Message>
          )}
        </>
      )}
    </main>
  );
};

export const LegalIndex = () => {
  const { s, lang } = useLegalText();
  const state = useFetch("legal/documents", { language: lang });
  useEffect(() => window.scrollTo(0, 0), []);
  return (
    <main className="lg-root" data-no-translate="true">
      <Hero title={s("centre")} crumb={s("centre")} />
      {state.loading ? <Skeleton /> : state.error ? <Message title={s("error")}><button type="button" className="lg-btn" onClick={state.reload}>{s("retry")}</button></Message> : (
        <div className="lg-wrap">
          {state.data.documents.length === 0 && <p className="lg-notice">{s("none")}</p>}
          <div className="lg-index">
            {state.data.documents.map((d) => (
              <Link key={d.document_type} to={pathFor(d)} className="lg-card"><FiFileText aria-hidden="true" /><b>{d.title}</b><span>{d.description}</span><small>{s("version")} {d.version} · {formatDate(d.effective_date, lang)}</small></Link>
            ))}
            <Link to="/faq" className="lg-card"><FiFileText aria-hidden="true" /><b>{s("faqTitle")}</b></Link>
          </div>
          <SupportCard />
        </div>
      )}
    </main>
  );
};

export default LegalPage;
