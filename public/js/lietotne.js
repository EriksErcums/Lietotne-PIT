/* =====================================================================
   Lietotne - neliels JavaScript (PPA 1.2.): darbības caur JSON API.
   Lapas attēlo serveris (skati/*.html); JS tikai nosūta formas, maina
   grozu bez lapas pārlādes un parāda kļūdas.
   Drošība: dati DOM tiek ievietoti tikai ar textContent (XSS aizsardzība),
   katram ne-GET pieprasījumam tiek pievienots CSRF žetons.
   ===================================================================== */
(function () {
  "use strict";

  const MAX_ATTELS = 2 * 1024 * 1024;
  const ATTELS_PAR_LIELU = "Attēls nedrīkst būt lielāks par 2 MB.";

  const csrf = () => document.querySelector('meta[name="csrf-token"]')?.content || "";

  /** API izsaukums. Atgriež { ok, statuss, dati }. */
  async function api(metode, cels, dati) {
    const opcijas = {
      method: metode,
      credentials: "same-origin",
      headers: { Accept: "application/json" },
    };
    if (metode !== "GET") {
      opcijas.headers["X-CSRF-Token"] = csrf();
      if (dati instanceof FormData) {
        opcijas.body = dati; // multipart (attēlu augšupielāde) - Content-Type uzliek pārlūks
      } else {
        opcijas.headers["Content-Type"] = "application/json";
        opcijas.body = JSON.stringify(dati || {});
      }
    }
    try {
      const atbilde = await fetch(cels, opcijas);
      let json = {};
      try { json = await atbilde.json(); } catch (_) { /* tukša atbilde */ }
      return { ok: atbilde.ok, statuss: atbilde.status, dati: json };
    } catch (_) {
      return { ok: false, statuss: 0, dati: { kluda: "Nav savienojuma ar serveri. Pārbaudiet interneta pieslēgumu." } };
    }
  }

  /** "1831.53" -> "1 831,53 EUR" - tāpat kā servera filtrs eur (PPS 3.2.5.). */
  function eur(summa) {
    const [vesela, dalas = "00"] = String(summa).split(".");
    const ar_atstarpem = vesela.replace(/\B(?=(\d{3})+(?!\d))/g, " ");
    return `${ar_atstarpem},${(dalas + "00").slice(0, 2)} EUR`;
  }

  /* ------------------------------------------------------------ paziņojumi */
  function pazinot(teksts, { kluda = false, saite = null } = {}) {
    const konteiners = document.querySelector("[data-pazinojumi]");
    if (!konteiners) return;
    const el = document.createElement("div");
    el.className = "pazinojums" + (kluda ? " pazinojums--kluda" : "");
    el.setAttribute("role", kluda ? "alert" : "status");
    const p = document.createElement("span");
    p.textContent = teksts;
    el.append(p);
    if (saite) {
      const a = document.createElement("a");
      a.href = saite.href;
      a.textContent = saite.teksts;
      el.append(a);
    }
    konteiners.append(el);
    setTimeout(() => {
      el.classList.add("ir-aizejoss");
      setTimeout(() => el.remove(), 300);
    }, kluda ? 6000 : 3500);
  }

  function kludasTeksts(rez) {
    const d = rez.dati || {};
    if (rez.statuss === 413) return "Fails ir pārāk liels (maksimums 2 MB).";
    if (d.kludas) {
      const pirma = Object.values(d.kludas)[0];
      if (pirma) return pirma;
    }
    let teksts = d.kluda || "Darbību neizdevās izpildīt. Lūdzu, mēģiniet vēlreiz.";
    if (Array.isArray(d.nepietiek) && d.nepietiek.length) teksts += " " + d.nepietiek.join("; ");
    return teksts;
  }

  /** Paziņojums, kas jāparāda pēc lapas pārlādes vai pārejas (sessionStorage). */
  function pazinotPecParlades(teksts) {
    try { sessionStorage.setItem("lietotne-zina", teksts); } catch (_) { /* privātais režīms */ }
  }

  function atjaunotGrozaSkaitu(skaits) {
    document.querySelectorAll("[data-groza-skaits]").forEach((el) => {
      el.textContent = String(skaits);
      el.classList.toggle("ir-tuksa", Number(skaits) === 0);
      el.classList.remove("ir-mainits");
      void el.offsetWidth; // pārstartē animāciju
      el.classList.add("ir-mainits");
    });
  }

  /* ------------------------------------------------------------ formas ar data-api */
  function formasDati(forma) {
    const dati = {};
    for (const el of forma.elements) {
      if (!el.name || el.disabled) continue;
      if (el.type === "radio") { if (el.checked) dati[el.name] = el.value; continue; }
      if (el.type === "file") continue;
      dati[el.name] = el.type === "checkbox" ? el.checked : el.value;
    }
    return dati;
  }

  function notiritKludas(forma) {
    forma.querySelectorAll("[data-kluda]").forEach((el) => (el.textContent = ""));
    forma.querySelectorAll('[aria-invalid="true"]').forEach((el) => el.removeAttribute("aria-invalid"));
    const zina = forma.querySelector("[data-formas-zina]");
    if (zina) { zina.textContent = ""; zina.className = "formas-zina"; }
  }

  function paraditKludas(forma, rez) {
    const zina = forma.querySelector("[data-formas-zina]");
    const kludas = (rez.dati && rez.dati.kludas) || {};
    let pirmais = null;
    for (const [lauks, teksts] of Object.entries(kludas)) {
      const vieta = forma.querySelector(`[data-kluda="${CSS.escape(lauks)}"]`);
      const ievade = forma.querySelector(`[name="${CSS.escape(lauks)}"]`);
      if (vieta) vieta.textContent = teksts;
      if (ievade) {
        ievade.setAttribute("aria-invalid", "true");
        pirmais = pirmais || ievade;
      }
    }
    if (zina) {
      zina.textContent = Object.keys(kludas).length
        ? (rez.dati.kluda || "Lūdzu, izlabojiet atzīmētos laukus.")
        : kludasTeksts(rez);
    }
    (pirmais || zina)?.focus?.();
  }

  async function iesniegtFormu(notikums) {
    const forma = notikums.target.closest("form[data-api]");
    if (!forma) return;
    notikums.preventDefault();

    const poga = forma.querySelector('[type="submit"]');
    notiritKludas(forma);
    poga?.classList.add("ir-ielade");
    poga?.setAttribute("aria-busy", "true");

    // Attēls > 2 MB tiek noraidīts jau pārlūkā - kļūda pie lauka, fails netiek sūtīts (P7.1, PZ.001)
    for (const lauks of forma.querySelectorAll('input[type="file"]')) {
      const fails = lauks.files && lauks.files[0];
      if (fails && fails.size > MAX_ATTELS) {
        poga?.classList.remove("ir-ielade");
        poga?.removeAttribute("aria-busy");
        paraditKludas(forma, { dati: { kluda: "Ievadītie dati nav korekti.", kludas: { [lauks.name]: ATTELS_PAR_LIELU } } });
        return;
      }
    }
    const dati = forma.hasAttribute("data-multipart") ? new FormData(forma) : formasDati(forma);
    const rez = await api(forma.dataset.metode || "POST", forma.dataset.api, dati);
    // Ja serveris tomēr noraida pārāk lielu pieprasījumu (413) - kļūda pie attēla lauka
    if (rez.statuss === 413 && forma.querySelector('input[type="file"]')) {
      rez.dati = { kluda: "Ievadītie dati nav korekti.", kludas: { [forma.querySelector('input[type="file"]').name]: ATTELS_PAR_LIELU } };
    }

    poga?.classList.remove("ir-ielade");
    poga?.removeAttribute("aria-busy");

    if (!rez.ok) {
      paraditKludas(forma, rez);
      return;
    }

    if (forma.hasAttribute("data-pieslegsanas")) {
      // P1.2 5. solis: pagaidu parole -> paroles maiņa; administrators -> L20; pircējs -> atpakaļ
      const pec = forma.dataset.pec || "/";
      if (rez.dati.jamaina_parole) window.location.assign("/konts#parole");
      else if (rez.dati.lietotajs?.loma === "administrators" && !pec.startsWith("/admin")) window.location.assign("/admin");
      else window.location.assign(pec);
      return;
    }
    // Servera norādītā nākamā lapa (piem., apmaksas sistēma pēc pasūtījuma izveides)
    if (rez.dati.pec || forma.dataset.pec) {
      window.location.assign(rez.dati.pec || forma.dataset.pec);
      return;
    }
    if (forma.hasAttribute("data-atiestatit")) forma.reset();
    const zina = forma.querySelector("[data-formas-zina]");
    if (zina) {
      zina.className = "formas-zina zina--veiksme";
      zina.textContent = rez.dati.zina || "Saglabāts.";
    } else {
      pazinot(rez.dati.zina || "Saglabāts.");
    }
  }

  /* ------------------------------------------------------------ P3.1 pievienot grozam */
  async function pievienotGrozam(notikums) {
    const forma = notikums.target.closest("form[data-grozs-pievienot]");
    if (!forma) return;
    notikums.preventDefault();

    const poga = forma.querySelector('[type="submit"]');
    poga?.classList.add("ir-ielade");
    const dati = formasDati(forma);
    const rez = await api("POST", "/api/grozs", { kods: dati.kods, daudzums: Number(dati.daudzums) || 0 });
    poga?.classList.remove("ir-ielade");

    if (rez.ok) {
      atjaunotGrozaSkaitu(rez.dati.grozs.precu_skaits);
      pazinot(rez.dati.zina || "Prece pievienota grozam.", { saite: { href: "/grozs", teksts: "Uz grozu" } });
      const lauks = forma.querySelector('[name="daudzums"]');
      if (lauks) lauks.value = "1";
    } else {
      pazinot(kludasTeksts(rez), { kluda: true });
    }
  }

  /* ------------------------------------------------------------ P3.2 groza labošana (L04) */
  function atjaunotGrozu(grozs) {
    const rindas = new Map(grozs.rindas.map((r) => [r.kods, r]));
    document.querySelectorAll("[data-rinda]").forEach((el) => {
      const r = rindas.get(el.dataset.rinda);
      if (!r) { el.remove(); return; }
      el.querySelector("[data-daudzums]").value = String(r.daudzums);
      el.querySelector("[data-rindas-summa]").textContent = eur(r.summa_ar_pvn);
      el.dataset.ieprieksejais = String(r.daudzums);
    });
    document.querySelectorAll("[data-summa]").forEach((el) => {
      el.textContent = eur(grozs[el.dataset.summa]);
    });
    atjaunotGrozaSkaitu(grozs.precu_skaits);
    if (grozs.rindas.length === 0) {
      document.querySelector("[data-grozs]")?.remove();
      document.querySelector("[data-grozs-tukss]")?.removeAttribute("hidden");
    }
  }

  async function mainitDaudzumu(rinda, jaunais) {
    const ievade = rinda.querySelector("[data-daudzums]");
    const ieprieksejais = rinda.dataset.ieprieksejais || ievade.defaultValue;
    if (Number.isNaN(jaunais) || jaunais < 0 || jaunais > 99) {
      ievade.value = ieprieksejais;
      pazinot("Daudzumam jābūt veselam skaitlim no 0 līdz 99.", { kluda: true });
      return;
    }
    rinda.classList.add("ir-ielade");
    const kods = encodeURIComponent(rinda.dataset.rinda);
    const rez = jaunais === 0
      ? await api("DELETE", `/api/grozs/${kods}`)
      : await api("PATCH", `/api/grozs/${kods}`, { daudzums: jaunais });
    rinda.classList.remove("ir-ielade");

    if (rez.ok) {
      atjaunotGrozu(rez.dati.grozs);
      if (jaunais === 0) pazinot("Prece izņemta no groza.");
    } else {
      ievade.value = ieprieksejais;
      pazinot(kludasTeksts(rez), { kluda: true });
    }
  }

  function grozaKlikskis(notikums) {
    const poga = notikums.target.closest("[data-rinda] [data-darbiba]");
    if (!poga) return;
    const rinda = poga.closest("[data-rinda]");
    const pasreizejais = parseInt(rinda.querySelector("[data-daudzums]").value, 10) || 0;
    const darbiba = poga.dataset.darbiba;
    if (darbiba === "vairak") mainitDaudzumu(rinda, Math.min(99, pasreizejais + 1));
    else if (darbiba === "mazak") mainitDaudzumu(rinda, Math.max(0, pasreizejais - 1));
    else if (darbiba === "nonemt") mainitDaudzumu(rinda, 0);
  }

  function grozaIevade(notikums) {
    const ievade = notikums.target.closest("[data-rinda] [data-daudzums]");
    if (!ievade) return;
    const vertiba = ievade.value.trim();
    mainitDaudzumu(ievade.closest("[data-rinda]"), /^\d+$/.test(vertiba) ? parseInt(vertiba, 10) : NaN);
  }

  /* ------------------------------------------------------------ darbību pogas (L12, L10, L21) */
  async function darbibasPoga(notikums) {
    const poga = notikums.target.closest("[data-darbiba-api]");
    if (!poga) return;
    if (poga.dataset.apstiprinat && !window.confirm(poga.dataset.apstiprinat)) return;
    poga.classList.add("ir-ielade");
    poga.disabled = true;
    const rez = await api(poga.dataset.metode || "POST", poga.dataset.darbibaApi);
    poga.classList.remove("ir-ielade");
    poga.disabled = false;
    if (!rez.ok) {
      pazinot(kludasTeksts(rez), { kluda: true });
      return;
    }
    if (rez.dati.pec) {
      window.location.assign(rez.dati.pec);
      return;
    }
    if (rez.dati.zina) pazinotPecParlades(rez.dati.zina);
    window.location.reload();
  }

  /* ------------------------------------------------------------ L08 piegādes izmaksas */
  function centi(teksts) {
    const [v, d = "0"] = String(teksts).split(".");
    return parseInt(v, 10) * 100 + parseInt((d + "00").slice(0, 2), 10);
  }
  function noCentiem(c) {
    return `${Math.floor(c / 100)}.${String(c % 100).padStart(2, "0")}`;
  }
  function parrekinatNoformesanu(notikums) {
    const radio = notikums.target.closest('form[data-noformesana] input[name="piegades_veida_id"]');
    if (!radio) return;
    const kopsumma = document.querySelector("[data-kopsumma]");
    const izmaksas = radio.dataset.izmaksas;
    document.querySelector("[data-piegades-izmaksas]").textContent = eur(izmaksas);
    kopsumma.textContent = eur(noCentiem(centi(kopsumma.dataset.precuSumma) + centi(izmaksas)));
  }

  /* ------------------------------------------------------------ atslēgšanās */
  async function atslegties(notikums) {
    if (!notikums.target.closest("[data-atslegties]")) return;
    await api("POST", "/api/lietotaji/atslegties");
    window.location.assign("/");
  }

  /* ------------------------------------------------------------ kārtošana bez pogas */
  function automatiskaForma(notikums) {
    const forma = notikums.target.closest("form[data-automatiski]");
    if (forma && notikums.target.tagName === "SELECT") forma.submit();
  }

  /* ------------------------------------------------------------ inicializācija */
  document.addEventListener("submit", (n) => {
    if (n.target.matches("form[data-grozs-pievienot]")) pievienotGrozam(n);
    else if (n.target.matches("form[data-api]")) iesniegtFormu(n);
  });
  document.addEventListener("click", (n) => { grozaKlikskis(n); atslegties(n); darbibasPoga(n); });
  document.addEventListener("change", (n) => { grozaIevade(n); automatiskaForma(n); parrekinatNoformesanu(n); });

  document.addEventListener("DOMContentLoaded", () => {
    try {
      const zina = sessionStorage.getItem("lietotne-zina");
      if (zina) { sessionStorage.removeItem("lietotne-zina"); pazinot(zina); }
    } catch (_) { /* privātais režīms */ }
    // L08: kopsumma atbilst sākotnēji atzīmētajam piegādes veidam
    const atzimets = document.querySelector('form[data-noformesana] input[name="piegades_veida_id"]:checked');
    if (atzimets) parrekinatNoformesanu({ target: atzimets });
    document.querySelectorAll("[data-groza-skaits]").forEach((el) =>
      el.classList.toggle("ir-tuksa", el.textContent.trim() === "0"));
    document.querySelectorAll("[data-rinda]").forEach((el) => {
      el.dataset.ieprieksejais = el.querySelector("[data-daudzums]").value;
    });
    // Mazos ekrānos filtru panelis sākotnēji aizvērts (ja nav kļūdu)
    const filtri = document.querySelector(".filtri__panelis");
    if (filtri && window.matchMedia("(max-width: 960px)").matches && !filtri.querySelector(".lauks__kluda:not(:empty)")) {
      filtri.removeAttribute("open");
    }
  });
})();
