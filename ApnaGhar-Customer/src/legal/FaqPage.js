import React, { useEffect, useState } from "react";
import { FiChevronDown, FiSearch } from "react-icons/fi";
import DefaultFAQ from "../dashboard/FAQ";
import { useFetch } from "./legalApi";
import { BackToTop, Hero, Message, Related, Skeleton, SupportCard } from "./LegalPage";
import { LANG_NAME, useLegalText } from "./strings";
import "./legal.css";

const plain = (html) => new DOMParser().parseFromString(html, "text/html").body.textContent || "";

const FaqPage = () => {
  const { s, lang } = useLegalText();
  const state = useFetch("legal/faqs", { language: lang });
  const [term, setTerm] = useState("");
  const [category, setCategory] = useState("");
  const [open, setOpen] = useState("");
  useEffect(() => window.scrollTo(0, 0), []);

  if (state.data && state.data.faqs.length === 0) return <DefaultFAQ />;   // nothing activated yet: the existing questions stay
  const all = state.data?.faqs || [];
  const q = term.trim().toLowerCase();
  const rows = all.filter((f) => (!category || f.category === category) && (!q || `${f.question} ${plain(f.answer)}`.toLowerCase().includes(q)));
  const categories = [...new Set(all.map((f) => f.category))];
  return (
    <main className="lg-root" data-no-translate="true">
      <Hero title={s("faqTitle")} />
      {state.loading ? <Skeleton /> : state.error ? <Message title={s("error")}><button type="button" className="lg-btn" onClick={state.reload}>{s("retry")}</button></Message> : (
        <div className="lg-wrap lg-faq">
          {state.data.is_fallback && <p className="lg-notice" role="status">{s("fallback")} <b>{LANG_NAME[state.data.language]}</b>.</p>}
          <div className="lg-tools"><label className="lg-search"><FiSearch aria-hidden="true" /><input type="search" value={term} placeholder={s("faqSearch")} aria-label={s("faqSearch")} onChange={(e) => setTerm(e.target.value)} /></label></div>
          <div className="lg-chips">
            {["", ...categories].map((c) => <button key={c || "all"} type="button" aria-pressed={category === c} className={category === c ? "is-on" : ""} onClick={() => setCategory(c)}>{c || s("all")}</button>)}
          </div>
          {rows.length === 0 && <p className="lg-notice">{s("noFaq")}</p>}
          {categories.filter((c) => rows.some((f) => f.category === c)).map((c) => (
            <section key={c}>
              <h2 className="lg-faqcat">{c}</h2>
              {rows.filter((f) => f.category === c).map((f) => (
                <div key={f.id} className="lg-card lg-qa">
                  <h3><button type="button" aria-expanded={open === f.id} aria-controls={`faq-${f.id}`} onClick={() => setOpen((x) => (x === f.id ? "" : f.id))}>{f.question}<FiChevronDown aria-hidden="true" /></button></h3>
                  <div id={`faq-${f.id}`} hidden={open !== f.id} className="lg-answer" lang={state.data.language} dangerouslySetInnerHTML={{ __html: f.answer }} />
                </div>
              ))}
            </section>
          ))}
          <Related current="faq" />
          <SupportCard />
        </div>
      )}
      <BackToTop />
    </main>
  );
};

export default FaqPage;
