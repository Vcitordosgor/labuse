// CIRCUIT-P — la feuille de style de la page Circuit, portée FIDÈLEMENT de
// docs/CIRCUIT/maquette-circuit-v8.html (référence validée par Vic le 06/09/2026), scopée sous
// `.cxp`. Cinq couleurs d'état seulement (mint/ambre/rouge/gris/mauve) ; survol vert opaque contenu
// inversé (règle DA v3) ; aucune barre horizontale. `--jaune` ne sert QUE le focus clavier.
export const CIRCUIT_CSS = `
.cxp{--bg:#0f1512;--panel:#141b17;--panel-2:#1a221d;--line:rgba(255,255,255,.08);--line-2:rgba(255,255,255,.16);
 --text:#e7ece8;--muted:#94a099;--faint:#66716a;--mint:#4ADE80;--ink:#0b1a10;--mint-soft:rgba(74,222,128,.10);
 --mauve:#c084fc;--jaune:#facc15;--ambre:#f5b942;--rouge:#f87171;--gris:#6f7a73;
 --mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace;color:var(--text);
 font-size:13.5px;line-height:1.45;font-variant-numeric:tabular-nums}
.cxp *{box-sizing:border-box}
.cxp button{font:inherit;color:inherit;background:none;border:0;cursor:pointer;padding:0;text-align:left}
.cxp code{font-family:var(--mono);font-size:12px}
.cxp .muted{color:var(--muted)} .cxp .faint{color:var(--faint)}
/* onglets + boutons */
.cxp .tabs{display:flex;align-items:center;gap:2px;border-bottom:1px solid var(--line);margin-bottom:18px}
.cxp .tabs button{padding:12px 16px;color:var(--muted);border-bottom:2px solid transparent;margin-bottom:-1px;font-weight:500;font-size:13.5px}
.cxp .tabs button.on{color:var(--text);border-bottom-color:var(--mint)}
.cxp .tabs button:not(.on):hover{color:var(--text)}
.cxp .tabs .n{color:var(--faint);font-weight:400;margin-left:6px}
.cxp .tabs .on .n{color:var(--ambre)}
.cxp .tabs .actions{margin-left:auto;display:flex;gap:8px;padding:7px 0}
.cxp .btn{padding:7px 13px;border:1px solid var(--line-2);color:var(--text);border-radius:6px;font-weight:600;font-size:12.5px;white-space:nowrap}
.cxp .btn:hover{background:var(--mint);border-color:var(--mint);color:var(--ink)}
.cxp .btn.mint{border-color:var(--mint);color:var(--mint)} .cxp .btn.mint:hover{background:var(--mint);color:var(--ink)}
.cxp .btn.mauve{border-color:var(--mauve);color:var(--mauve)} .cxp .btn.mauve:hover{background:var(--mauve);color:var(--ink)}
.cxp .btn.ambre{border-color:var(--ambre);color:var(--ambre)} .cxp .btn.ambre:hover{background:var(--ambre);color:var(--ink)}
.cxp .btn[disabled]{opacity:.35;pointer-events:none}
.cxp .tab{display:none} .cxp .tab.on{display:block}
/* résumé */
.cxp .res{max-width:1000px}
.cxp .res h1{font-size:28px;font-weight:650;letter-spacing:-.02em;margin:4px 0 4px} .cxp .res h1 b{color:var(--ambre);font-weight:650}
.cxp .res .sub{color:var(--muted);margin-bottom:18px;font-size:14px}
.cxp .tbar{display:flex;align-items:center;gap:12px;margin:-6px 0 16px;padding:9px 13px;border-radius:8px;font-size:12.5px;border:1px solid var(--line);background:var(--panel)}
.cxp .tbar.run{border-color:var(--mint);color:var(--text)} .cxp .tbar.ok{border-color:var(--mint);color:var(--text)} .cxp .tbar.echec{border-color:var(--rouge);color:var(--text)} .cxp .tbar.info{border-color:var(--ambre);color:var(--text)}
.cxp .tbar .pct{flex:0 0 120px;height:6px;border-radius:3px;background:var(--line);overflow:hidden} .cxp .tbar .pct i{display:block;height:100%;background:var(--mint)}
.cxp .tbar .tx{flex:1} .cxp .tbar .x{flex:0 0 auto;color:var(--muted);font-size:13px;padding:0 4px} .cxp .tbar .x:hover{color:var(--text)}
.cxp .kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:0 0 26px}
.cxp .kpi{padding:12px 14px;border:1px solid var(--line);border-radius:8px;background:var(--panel)}
.cxp .kpi .v{font-size:20px;font-weight:650;letter-spacing:-.02em} .cxp .kpi .v small{font-size:13px;color:var(--muted);font-weight:500;margin-left:4px}
.cxp .kpi .l{color:var(--muted);font-size:12px;margin-top:2px}
.cxp button.kpi.lien{display:block;width:100%;transition:border-color .12s} .cxp button.kpi.lien:hover{border-color:var(--mint)} .cxp button.kpi.lien:hover .l{color:var(--text)}
.cxp .sect{display:flex;align-items:baseline;gap:10px;margin:24px 0 8px}
.cxp .sect h2{margin:0;font-size:13px;font-weight:600;color:var(--text)} .cxp .sect span{color:var(--faint);font-size:12px}
.cxp .item{display:grid;grid-template-columns:44px 1fr auto;gap:0 14px;align-items:center;padding:12px 14px 12px 12px;border:1px solid var(--line);border-radius:8px;background:var(--panel);margin-bottom:6px;width:100%}
.cxp .item:hover{border-color:var(--line-2);background:var(--panel-2)}
.cxp .item .num{font-size:18px;font-weight:650;letter-spacing:-.02em;text-align:center;padding:4px 0;border-radius:6px;background:var(--panel-2)}
.cxp .item.rouge .num{color:var(--rouge)} .cxp .item.ambre .num{color:var(--ambre)} .cxp .item.gris .num{color:var(--muted)} .cxp .item.mint .num{color:var(--mint)} .cxp .item.mauve .num{color:var(--mauve)}
.cxp .item .t{font-weight:600;font-size:14px;display:block} .cxp .item .d{color:var(--muted);font-size:12.5px;display:block;margin-top:2px}
.cxp .item .go{color:var(--mint);font-size:12.5px;font-weight:600;white-space:nowrap}
.cxp .item:hover .go{text-decoration:underline;text-underline-offset:3px}
.cxp .okline{display:flex;align-items:center;gap:10px;padding:12px 14px;border:1px solid var(--line);border-radius:8px;color:var(--muted);margin-top:6px}
.cxp .okline i{width:8px;height:8px;border-radius:50%;background:var(--mint);flex:none} .cxp .okline b{color:var(--text);font-weight:600}
/* circuit */
.cxp .cbar{display:flex;align-items:center;gap:14px;margin-bottom:16px;flex-wrap:wrap}
.cxp .cbar input{flex:1;background:var(--panel);border:1px solid var(--line);color:var(--text);padding:7px 11px;border-radius:6px;font:inherit;min-width:300px}
.cxp .cbar input::placeholder{color:var(--faint)}
.cxp .sw{display:inline-flex;align-items:center;gap:8px;color:var(--muted);font-size:12.5px;cursor:pointer;user-select:none}
.cxp .sw .tr{width:32px;height:18px;border-radius:9px;border:1px solid var(--line-2);position:relative;background:var(--panel-2)}
.cxp .sw .tr i{position:absolute;top:2px;left:2px;width:12px;height:12px;border-radius:50%;background:var(--muted);transition:transform .15s}
.cxp .sw.on .tr{border-color:var(--mint);background:var(--mint-soft)} .cxp .sw.on .tr i{transform:translateX(14px);background:var(--mint)} .cxp .sw.on{color:var(--text)}
.cxp .legend{color:var(--faint);font-size:12px;margin-left:auto;display:flex;gap:14px}
.cxp .legend i{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:5px;vertical-align:middle}
.cxp .diagram{position:relative;display:grid;grid-template-columns:400px 200px 400px;column-gap:90px;justify-content:center;align-items:start}
.cxp .diagram svg{position:absolute;inset:0;width:100%;height:100%;pointer-events:none;overflow:visible}
.cxp .colh{display:flex;align-items:baseline;gap:8px;margin:0 0 10px 2px} .cxp .colh b{font-weight:600} .cxp .colh span{color:var(--faint);font-size:12px}
.cxp .node{border:1px solid var(--line);border-radius:8px;background:var(--panel);margin-bottom:8px;position:relative}
.cxp .node .hd{display:grid;grid-template-columns:1fr auto;gap:2px 12px;padding:11px 14px;cursor:pointer;width:100%;align-items:center}
.cxp .node .hd:hover{background:var(--panel-2)}
.cxp .node .hd .t{font-weight:600;font-size:13.5px} .cxp .node .hd .c{color:var(--faint);font-size:12px;text-align:right}
.cxp .dots{display:flex;gap:3px;flex-wrap:wrap;margin-top:6px} .cxp .dots i{width:7px;height:7px;border-radius:50%;display:block;background:var(--mint);opacity:.85}
.cxp .dots i.ambre{background:var(--ambre)} .cxp .dots i.rouge{background:var(--rouge)} .cxp .dots i.gris{background:var(--gris);opacity:.5} .cxp .dots i.mauve{background:var(--mauve)}
.cxp .node .hd .av{color:var(--ambre);font-size:12px;text-align:right} .cxp .node .hd .av.rouge{color:var(--rouge)} .cxp .node .hd .av.ok{color:var(--faint)}
.cxp .node .rows{display:none;border-top:1px solid var(--line);padding:4px 6px 6px}
.cxp .node.open .rows{display:block}
.cxp .node.open{border-color:var(--line-2)}
.cxp .row{display:grid;grid-template-columns:10px 1fr auto;gap:0 10px;align-items:center;padding:7px 8px;border-radius:6px;width:100%}
.cxp .row:hover{background:var(--mint);color:var(--ink)} .cxp .row:hover *{color:var(--ink) !important}
.cxp .row i{width:8px;height:8px;border-radius:50%;background:var(--mint);display:block} .cxp .row i.ambre{background:var(--ambre)} .cxp .row i.rouge{background:var(--rouge)} .cxp .row i.gris{background:var(--gris)} .cxp .row i.mauve{background:var(--mauve)}
.cxp .row .nm{font-size:13px;font-weight:500;line-height:1.25} .cxp .row .mt{color:var(--muted);font-size:11.5px;margin-top:2px;grid-column:2}
.cxp .row .st{font-size:11.5px;color:var(--muted);white-space:nowrap;grid-row:span 2;align-self:center} .cxp .row .st.ambre{color:var(--ambre)} .cxp .row .st.rouge{color:var(--rouge)} .cxp .row .st.mauve{color:var(--mauve)}
.cxp .row.hide{display:none}
.cxp .node.dim{opacity:.25} .cxp .node.lit{border-color:var(--mint)} .cxp .node.sel{box-shadow:0 0 0 1px var(--mint),0 0 18px rgba(74,222,128,.22);border-color:var(--mint)}
.cxp .pump{border:1px solid var(--line-2);border-radius:10px;background:var(--panel);padding:16px 16px 14px;position:sticky;top:16px;cursor:pointer}
.cxp .pump:hover{border-color:var(--mint)}
.cxp .pump .t{font-size:16px;font-weight:650} .cxp .pump .d{color:var(--muted);font-size:12.5px;margin-top:2px}
.cxp .pump .run{display:inline-block;margin-top:10px;padding:3px 9px;border:1px solid var(--mint);color:var(--mint);border-radius:5px;font-family:var(--mono);font-size:12px}
.cxp .pump .st{margin-top:10px;padding-top:10px;border-top:1px solid var(--line);font-size:12.5px} .cxp .pump .st.ambre{color:var(--ambre)} .cxp .pump .st.rouge{color:var(--rouge)} .cxp .pump .st.mint{color:var(--mint)}
.cxp .pump.lit{border-color:var(--mint);box-shadow:0 0 0 1px var(--mint),0 0 22px rgba(74,222,128,.25)}
.cxp path.pipe{stroke:rgba(255,255,255,.16);stroke-width:2;fill:none}
.cxp path.flow{stroke:var(--mint);stroke-width:2.5;fill:none;stroke-dasharray:6 7;animation:cxpflow .9s linear infinite}
.cxp path.fuite{stroke:var(--rouge);stroke-width:2;fill:none;stroke-dasharray:5 6;opacity:.8}
@keyframes cxpflow{to{stroke-dashoffset:-13}}
@media (prefers-reduced-motion:reduce){.cxp path.flow{animation:none}}
/* détail */
.cxp .detail{display:none} .cxp .detail.on{display:block} .cxp .diagram.off,.cxp .cbar.off{display:none}
.cxp .back{display:inline-flex;align-items:center;gap:8px;color:var(--muted);margin-bottom:14px;font-size:13px} .cxp .back:hover{color:var(--mint)}
.cxp .dh{display:flex;align-items:flex-start;gap:16px;flex-wrap:wrap;margin-bottom:18px}
.cxp .dh h1{font-size:24px;font-weight:650;letter-spacing:-.02em;margin:0 0 2px} .cxp .dh .m{color:var(--muted)}
.cxp .dh .state{margin-left:auto;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.cxp .pill{display:inline-flex;align-items:center;gap:7px;padding:4px 11px;border-radius:14px;border:1px solid;font-size:12px;font-weight:600}
.cxp .pill i{width:7px;height:7px;border-radius:50%} .cxp .pill.mint{color:var(--mint);border-color:var(--mint)} .cxp .pill.mint i{background:var(--mint)}
.cxp .pill.ambre{color:var(--ambre);border-color:var(--ambre)} .cxp .pill.ambre i{background:var(--ambre)} .cxp .pill.rouge{color:var(--rouge);border-color:var(--rouge)} .cxp .pill.rouge i{background:var(--rouge)}
.cxp .pill.gris{color:var(--muted);border-color:var(--line-2)} .cxp .pill.gris i{background:var(--gris)} .cxp .pill.mauve{color:var(--mauve);border-color:var(--mauve)} .cxp .pill.mauve i{background:var(--mauve)}
.cxp .dg{display:grid;grid-template-columns:1.1fr 1fr;gap:14px;align-items:start}
.cxp .card{border:1px solid var(--line);border-radius:10px;background:var(--panel);padding:14px 16px;margin-bottom:14px}
.cxp .card h3{margin:0 0 10px;font-size:12px;font-weight:600;color:var(--muted);letter-spacing:.03em;text-transform:uppercase}
.cxp .kv{display:grid;grid-template-columns:150px 1fr;gap:7px 12px} .cxp .kv div:nth-child(odd){color:var(--muted)}
.cxp .actions{display:flex;gap:8px;margin-top:14px;flex-wrap:wrap}
.cxp .ctrl{display:grid;grid-template-columns:1fr auto 70px;gap:5px 12px;font-size:12.5px} .cxp .ctrl .n{color:var(--muted)} .cxp .ctrl .v{text-align:right}
.cxp .ctrl .verdict{text-align:right;font-weight:600} .cxp .ctrl .verdict.ok{color:var(--mint)} .cxp .ctrl .verdict.ko{color:var(--ambre)} .cxp .ctrl .verdict.bloq{color:var(--rouge)}
.cxp .chip{display:inline-block;padding:2px 8px;border-radius:5px;background:var(--panel-2);border:1px solid var(--line);margin:2px 4px 2px 0;font-size:12px;white-space:nowrap;cursor:pointer}
.cxp .chip:hover{border-color:var(--mint);color:var(--mint)} .cxp .chip.rouge{color:var(--rouge);border-color:var(--rouge)} .cxp .chip.ambre{color:var(--ambre);border-color:var(--ambre)} .cxp .chip.mauve{color:var(--mauve);border-color:rgba(192,132,252,.5)}
.cxp ul.list{list-style:none;margin:0;padding:0} .cxp ul.list li{display:flex;justify-content:space-between;gap:12px;padding:8px 0;border-top:1px solid var(--line);align-items:center} .cxp ul.list li:first-child{border-top:0}
.cxp .tag{font-size:11px;padding:1px 6px;border:1px solid var(--line-2);border-radius:4px;color:var(--muted);white-space:nowrap;margin-left:4px}
.cxp .tag.mint{color:var(--mint);border-color:var(--mint)} .cxp .tag.ambre{color:var(--ambre);border-color:var(--ambre)} .cxp .tag.rouge{color:var(--rouge);border-color:var(--rouge)} .cxp .tag.mauve{color:var(--mauve);border-color:var(--mauve)}
.cxp .ref{margin-top:8px;padding:9px 12px;border-left:2px solid var(--mint);background:var(--panel-2);border-radius:0 6px 6px 0;font-size:12.5px}
.cxp .ref.ecart{border-left-color:var(--rouge)} .cxp .ref.choix{border-left-color:var(--gris)} .cxp .ref.modele{border-left-color:var(--mauve)} .cxp .ref.introuvable{border-left-color:var(--ambre)}
.cxp .ref .t{font-weight:600;margin-bottom:2px} .cxp .ref .x{color:var(--muted);font-style:italic;margin-top:2px}
.cxp .rep .v{font-weight:600} .cxp .rep .v.mint{color:var(--mint)} .cxp .rep .v.ambre{color:var(--ambre)} .cxp .rep .v.gris{color:var(--muted)}
.cxp .rep ul{margin:4px 0 0;padding-left:16px;color:var(--muted)} .cxp .rep .proof{margin-top:8px;padding:7px 10px;border-left:2px solid var(--mint);background:var(--panel-2)}
.cxp .two{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:8px 0} .cxp .two .v{font-size:24px;font-weight:650;letter-spacing:-.02em} .cxp .two .ok .v{color:var(--mint)} .cxp .two .ko .v{color:var(--rouge)} .cxp .two .l{color:var(--muted);font-size:12px}
/* journal */
.cxp .jf{display:flex;gap:6px;margin-bottom:14px;flex-wrap:wrap}
.cxp .jf button{padding:6px 11px;border:1px solid var(--line);border-radius:6px;color:var(--muted);font-size:12.5px} .cxp .jf button.on{border-color:var(--mint);color:var(--text);background:var(--mint-soft)}
.cxp .jl{display:grid;grid-template-columns:140px 110px 1fr 130px 200px;gap:0 14px;align-items:center;padding:10px 12px;border-bottom:1px solid var(--line);font-size:13px;width:100%;text-align:left}
.cxp .jl.h{color:var(--faint);font-size:11.5px;text-transform:uppercase;letter-spacing:.03em;border-bottom:1px solid var(--line-2)}
.cxp button.jl:hover{background:var(--panel-2)}
.cxp .jl .g{display:inline-flex;align-items:center;gap:7px} .cxp .jl .g i{width:7px;height:7px;border-radius:50%;background:var(--mint)} .cxp .jl .g i.ambre{background:var(--ambre)} .cxp .jl .g i.rouge{background:var(--rouge)} .cxp .jl .g i.mauve{background:var(--mauve)} .cxp .jl .g i.gris{background:var(--gris)}
.cxp .jl .r{color:var(--muted)} .cxp .jl .r.rouge{color:var(--rouge)} .cxp .jl .r.ambre{color:var(--ambre)}
.cxp button.jl.grp{width:100%} .cxp .jl.grp .chev{color:var(--faint);margin-left:4px}
.cxp .jl.sub{background:var(--panel);border-bottom:1px solid var(--line-2);font-size:12.5px} .cxp .jl.sub .muted{opacity:.85}
.cxp .jl .lienc{color:var(--text);text-decoration:underline;text-decoration-color:var(--line-3);text-underline-offset:2px} .cxp .jl .lienc:hover{text-decoration-color:var(--mint)}
.cxp .jpage{display:flex;gap:10px;align-items:center;margin-top:12px;color:var(--muted);font-size:12.5px}
.cxp .toast{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);background:var(--panel);border:1px solid var(--mint);padding:10px 14px;border-radius:6px;z-index:30;max-width:90vw}
/* DASHBOARD-4 D1 — bande des compteurs (= ceux des verrous) */
.cxp .cc-strip{display:flex;flex-wrap:wrap;gap:6px;align-items:baseline;margin:10px 0 16px;padding:9px 12px;border:1px solid var(--line);border-radius:8px;background:var(--panel);color:var(--muted);font-size:13px}
.cxp .cc-strip b{color:var(--text);font-weight:650;font-variant-numeric:tabular-nums} .cxp .cc-strip .cc-sep{color:var(--faint)} .cxp .cc-strip .cc-plus{color:var(--faint)}
/* DASHBOARD-4 D2 — bloc verrous joués à la demande */
.cxp .verrous-bloc{margin:8px 0 20px} .cxp .verrous-tete{display:flex;align-items:center;gap:12px;margin:0 0 10px} .cxp .verrous-tete h2{font-size:15px;font-weight:600;flex:1}
.cxp details.item{display:block;grid-template-columns:none} .cxp details.item>summary{cursor:pointer} .cxp details.item[open]>summary{margin-bottom:8px}
.cxp .verrous-details{margin:0 0 2px 40px;padding:0 0 0 16px;list-style:disc;color:var(--muted);font-size:12px} .cxp .verrous-details li{margin:2px 0}
/* DASHBOARD-4 D7 — plafond agents + crédit, dans l'onglet Circuit */
.cxp .agents-info{margin:2px 0 14px;padding:9px 12px;border:1px solid var(--line);border-left:3px solid var(--mauve);border-radius:8px;background:var(--panel);color:var(--muted);font-size:13px}
.cxp .agents-info.off{border-left-color:var(--faint)} .cxp .agents-info b{color:var(--text)} .cxp .agents-info a{color:var(--mint)}
/* DASHBOARD-4b lot 2 — panneau « sens inverse » (élément → sources) */
.cxp .sens-inverse{margin-bottom:14px}
.cxp .si-input{width:100%;margin-top:8px;padding:9px 12px;border:1px solid var(--line-2);border-radius:8px;background:var(--panel-2);color:var(--text);font-size:13.5px}
.cxp .si-list{list-style:none;margin:10px 0 0;padding:0;display:flex;flex-direction:column;gap:10px}
.cxp .si-list li{border-top:1px solid var(--line);padding-top:10px} .cxp .si-list li:first-child{border-top:0;padding-top:0}
.cxp .si-el{font-size:13.5px;margin-bottom:5px} .cxp .si-el b{font-weight:650}
.cxp .si-src{display:flex;flex-wrap:wrap;gap:6px}
.cxp :focus-visible{outline:2px solid var(--jaune);outline-offset:2px}
/* ══ CIRCUIT-P4 (lot 2) — onglet « À faire » ══ */
.cxp .btn.ghost{border-color:transparent;color:var(--muted);font-weight:500}
.cxp .btn.ghost:hover{background:var(--panel-2);color:var(--text);border-color:transparent}
.cxp .af-head{display:flex;align-items:baseline;gap:12px;margin:4px 0 14px;flex-wrap:wrap}
.cxp .af-head h1{font-size:26px;font-weight:650;letter-spacing:-.02em;margin:0}
.cxp .af-head h1 b{color:var(--ambre);font-weight:650}
.cxp .af-head .when{color:var(--muted);font-size:13px}
.cxp .af-dates{color:var(--muted);font-size:12.5px;margin:0 0 16px} .cxp .af-dates span+span::before{content:"·";margin:0 8px;color:var(--faint)}
.cxp .af-calm .lienc{color:var(--mint);text-decoration:underline;text-underline-offset:2px}
.cxp .af-list{display:flex;flex-direction:column;gap:8px}
.cxp .af-item{display:grid;grid-template-columns:12px 1fr auto;gap:14px;align-items:center;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:14px 16px}
.cxp .af-item.rouge{border-color:rgba(248,113,113,.35)}
.cxp .af-item .dot{width:10px;height:10px;border-radius:50%;background:var(--ambre)}
.cxp .af-item.rouge .dot{background:var(--rouge)} .cxp .af-item.mint .dot{background:var(--mint)} .cxp .af-item.gris .dot{background:var(--gris)}
.cxp .af-item .t{font-weight:600;font-size:14px} .cxp .af-item .d{color:var(--muted);font-size:12.5px;margin-top:3px}
.cxp .af-acts{display:flex;gap:8px;align-items:center}
.cxp .af-calm{margin-top:22px;padding:14px 16px;border:1px dashed var(--line-2);border-radius:8px;color:var(--muted);font-size:13px}
.cxp .af-calm b{color:var(--text);font-weight:600}
.cxp .af-rules{margin-top:24px;color:var(--faint);font-size:12px}
/* ══ CIRCUIT-P4 (lot 3) — onglet « Sources » ══ */
.cxp .src-bar{display:flex;gap:10px;align-items:center;margin-bottom:12px;flex-wrap:wrap}
.cxp .src-bar .search{flex:1;min-width:240px;background:var(--panel);border:1px solid var(--line-2);border-radius:6px;padding:8px 12px;color:var(--text);font:inherit}
.cxp .src-bar .search::placeholder{color:var(--faint)}
.cxp .seg{display:flex;border:1px solid var(--line-2);border-radius:6px;overflow:hidden}
.cxp .seg button{padding:7px 12px;color:var(--muted);font-size:12.5px}
.cxp .seg button.on{background:var(--mint);color:var(--ink);font-weight:600}
.cxp .src-chips{display:flex;gap:6px;margin-bottom:14px;flex-wrap:wrap}
.cxp .src-chips .chip{display:flex;gap:6px;align-items:center;border:1px solid var(--line-2);border-radius:16px;padding:4px 11px;font-size:12.5px;color:var(--muted);background:none}
.cxp .src-chips .chip.on{color:var(--text)} .cxp .src-chips .chip i{width:8px;height:8px;border-radius:50%;display:inline-block}
.cxp table.src{width:100%;border-collapse:collapse}
.cxp table.src th{text-align:left;color:var(--faint);font-weight:500;font-size:11.5px;padding:6px 10px;border-bottom:1px solid var(--line)}
.cxp table.src td{padding:10px 10px;border-bottom:1px solid var(--line);vertical-align:top}
.cxp table.src tr.row{cursor:pointer} .cxp table.src tr.row:hover td{background:var(--panel-2)}
.cxp table.src .nm{font-weight:500} .cxp table.src .fam{color:var(--faint);font-size:12px}
.cxp table.src td.date{font-family:var(--mono);font-size:12px;white-space:nowrap}
.cxp table.src td.date small{display:block;color:var(--faint);font-family:inherit;font-size:11.5px}
.cxp table.src td.act{text-align:right;white-space:nowrap}
.cxp .clock{color:var(--faint);font-size:11.5px;margin-left:6px}
.cxp .src-why{color:var(--muted)} .cxp .src-foot{color:var(--faint);font-size:12px;margin-top:12px}
.cxp .stt{display:inline-flex;align-items:center;gap:7px;white-space:nowrap}
.cxp .stt i{width:9px;height:9px;border-radius:50%;display:inline-block;background:var(--gris)}
.cxp .stt.mint i{background:var(--mint)} .cxp .stt.ambre i{background:var(--ambre)} .cxp .stt.rouge i{background:var(--rouge)} .cxp .stt.gris i{background:var(--gris)}
.cxp .stt.ambre{color:var(--ambre)} .cxp .stt.rouge{color:var(--rouge)} .cxp .stt.gris{color:var(--muted)}
/* ══ CIRCUIT-P7 (lot 1) — en-tête (titre + sous-titre), cartes Sonde/Agents, résultat du contrôle ══ */
.cxp .cx-tete{display:flex;align-items:baseline;gap:14px;margin:2px 0 4px;flex-wrap:wrap}
.cxp .cx-tete h1{font-size:26px;font-weight:700;letter-spacing:-.02em;margin:0}
.cxp .cx-sous{color:var(--muted);font-size:14px}
.cxp .tabs .n.neutre{color:var(--faint)} .cxp .tabs .on .n.neutre{color:var(--faint)}
.cxp .controles{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:2px 0 18px}
.cxp .carte{border:1px solid var(--line);border-radius:8px;background:var(--panel)}
.cxp .controle{padding:14px 16px;display:flex;justify-content:space-between;align-items:center;gap:16px;margin:0}
.cxp .controle.agents{border-left:3px solid var(--mauve)}
.cxp .controle .titre{font-weight:600;display:flex;align-items:center;gap:8px}
.cxp .controle .desc{color:var(--muted);margin-top:4px;font-size:12.5px;line-height:1.5}
.cxp .controle .desc b{color:var(--text)}
.cxp .past{width:9px;height:9px;border-radius:50%;display:inline-block;flex:none;background:var(--gris)}
.cxp .past.ok{background:var(--mint)} .cxp .past.mauve{background:var(--mauve)} .cxp .past.ambre{background:var(--ambre)} .cxp .past.rouge{background:var(--rouge)}
.cxp .agents-cours{margin-top:10px;display:flex;align-items:center;gap:12px;color:var(--mauve);font-size:12.5px}
.cxp .agents-cours .barre{flex:1;height:6px;border-radius:9999px;background:var(--line);overflow:hidden}
.cxp .agents-cours .barre i{display:block;height:100%;background:var(--mauve);transition:width .4s linear}
.cxp .menu{position:relative;flex:none}
.cxp .menu-liste{position:absolute;right:0;top:38px;z-index:5;min-width:280px;background:var(--panel-2);border:1px solid var(--line-2);border-radius:6px;padding:6px}
.cxp .menu-liste button{display:block;width:100%;text-align:left;padding:8px 10px;border-radius:6px;color:var(--text)}
.cxp .menu-liste button:hover:not([disabled]){background:var(--mauve);color:var(--ink)}
.cxp .menu-liste button:hover:not([disabled]) .muted{color:var(--ink)}
.cxp .menu-liste button[disabled]{cursor:default} .cxp .menu-liste .sep{border-top:1px solid var(--line);margin:6px 0}
.cxp .menu-liste.confirm{min-width:320px;padding:12px}
.cxp .menu-liste.confirm .cf-txt{font-size:12.5px;color:var(--muted);line-height:1.5} .cxp .menu-liste.confirm .cf-txt b{color:var(--text)}
.cxp .menu-liste.confirm .cf-acts{display:flex;gap:8px;justify-content:flex-end;margin-top:12px}
/* OUTILS-S2 Lot C (C.3) — les deux cartouches Sonde/Agents deviennent deux boutons compacts sur une
   ligne ; leur explication (l'ancien texte des cartes) se replie derrière un « i » qui l'ouvre. */
.cxp .ctl-bar{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin:2px 0 18px}
.cxp .ctl-item{position:relative;display:flex;align-items:center;gap:6px}
.cxp .ctl-i{width:19px;height:19px;flex:none;border-radius:50%;border:1px solid var(--line-2);color:var(--muted);font-size:11px;font-weight:700;font-style:italic;display:inline-flex;align-items:center;justify-content:center;cursor:pointer}
.cxp .ctl-i:hover,.cxp .ctl-i[aria-expanded=true]{border-color:var(--mint);color:var(--mint)}
.cxp .ctl-pop{position:absolute;left:0;top:32px;z-index:6;width:min(360px,80vw);background:var(--panel-2);border:1px solid var(--line-2);border-radius:8px;padding:12px;font-size:12.5px;line-height:1.5;color:var(--muted)}
.cxp .ctl-pop .titre{font-weight:600;color:var(--text);display:flex;align-items:center;gap:8px;margin-bottom:6px}
.cxp .ctl-pop b{color:var(--text)}
.cxp .ctl-cours{flex-basis:100%}
.cxp .cx-verif{margin-bottom:16px}
.cxp .cx-verif-res{margin-top:10px;font-size:13px;line-height:1.6} .cxp .cx-verif-res b{color:var(--text);font-weight:600} .cxp .cx-verif-res b.r{color:var(--rouge)}
.cxp .cx-verif-res .lienc{color:var(--mint);text-decoration:underline;text-underline-offset:2px}
/* ══ CIRCUIT-P7 (lot 2) — tableau Sources à colonnes fixes (nom jamais tronqué, deux lignes) ══ */
.cxp .svt{margin-top:16px;border:1px solid var(--line);border-radius:8px;overflow:hidden;background:var(--panel)}
.cxp .svt-h,.cxp .svt-r{display:grid;grid-template-columns:minmax(0,1fr) 150px 130px 150px 150px 150px 132px 96px;gap:14px;align-items:center;padding:10px 16px}
.cxp .svt-h{height:36px;padding-top:0;padding-bottom:0;color:var(--faint);font-size:11.5px;text-transform:uppercase;letter-spacing:.03em;border-bottom:1px solid var(--line);background:var(--panel-2)}
.cxp .svt-r{min-height:56px;border-bottom:1px solid var(--line);cursor:pointer}
.cxp .svt-r:last-of-type{border-bottom:0} .cxp .svt-r:hover{background:var(--panel-2)}
.cxp .svt-nm{display:flex;gap:10px;align-items:flex-start;min-width:0}
.cxp .svt-nm .dot{width:9px;height:9px;border-radius:50%;flex:none;margin-top:5px;background:var(--gris)}
.cxp .svt-nm .dot.mint{background:var(--mint)} .cxp .svt-nm .dot.ambre{background:var(--ambre)} .cxp .svt-nm .dot.rouge{background:var(--rouge)} .cxp .svt-nm .dot.gris{background:var(--gris)}
.cxp .svt-nm .nm{font-weight:600;line-height:1.25;overflow-wrap:anywhere}
.cxp .svt-nm .fam{color:var(--faint);font-size:11.5px;margin-top:2px;overflow-wrap:anywhere}
.cxp .svt-nm .clock{color:var(--faint)}
.cxp .svt-r .cel{display:flex;flex-direction:column;font-size:12.5px;min-width:0;overflow-wrap:anywhere}
.cxp .svt-r .cel small{color:var(--faint);font-size:11.5px} .cxp .svt-r .cel.vide{color:var(--faint)}
.cxp .svt-r .act{text-align:right} .cxp .svt-r .act .btn{padding:5px 10px;font-size:12px}
/* INJECTION-SOLIDE-1 — colonne « Effet » : chip mauve = entre dans le classement (déclenche un calcul),
   chip neutre = lue directement (visible le lendemain). Le détail (phrase du mandat) sous le chip. */
.cxp .svt-effet .effet{display:inline-block;align-self:flex-start;font-size:11px;font-weight:600;padding:2px 7px;border-radius:999px;border:1px solid var(--line);color:var(--faint)}
.cxp .svt-effet .effet.classement{background:color-mix(in srgb,var(--mauve) 16%,transparent);border-color:var(--mauve);color:var(--mauve)}
.cxp .svt-foot{padding:12px 16px;color:var(--faint);font-size:12px;border-top:1px solid var(--line)}
/* ══ CIRCUIT-P7 (lot 3) — légende une ligne + interrupteur « ce qui cloche », recherche unique ══ */
.cxp .clegend{display:flex;gap:16px;align-items:center;margin:0 0 16px;color:var(--faint);font-size:12px;flex-wrap:wrap}
.cxp .clegend>span{display:inline-flex;align-items:center}
.cxp .clegend i{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:5px}
.cxp .clegend .sw{margin-left:auto}
.cxp .si-results{margin-bottom:14px}
.cxp .node.masque{display:none}
/* ══ COCKPIT-1 (Lot A) — le Tableau de bord : 3 sections, cartes PAR PROBLÈME ══ */
.cxp .ck{max-width:1000px}
.cxp .ck-sect{margin:0 0 34px}
.cxp .ck-head{display:flex;align-items:baseline;gap:12px;margin:0 0 14px}
.cxp .ck-head h2{margin:0;font-size:21px;font-weight:650;letter-spacing:-.02em}
.cxp .ck-head .sub{color:var(--muted);font-size:13px}
.cxp .ck-head .right{margin-left:auto}
.cxp .ck-card{display:grid;grid-template-columns:22px 1fr auto;gap:0 14px;align-items:center;padding:16px 18px;border:1px solid var(--line);border-radius:8px;background:var(--panel);margin-bottom:10px}
.cxp .ck-card:hover{border-color:var(--line-2)}
.cxp .ck-card.rouge{border-color:rgba(248,113,113,.35)}
.cxp .ck-dot{width:9px;height:9px;border-radius:50%;align-self:start;margin-top:5px;background:var(--gris)}
.cxp .ck-dot.jaune{background:var(--ambre)} .cxp .ck-dot.rouge{background:var(--rouge)} .cxp .ck-dot.gris{background:var(--gris)} .cxp .ck-dot.vert{background:var(--mint)}
.cxp .ck-card .ti{font-weight:600;font-size:15px;display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.cxp .ck-card .ph{color:var(--muted);font-size:13px;margin-top:5px;max-width:66ch}
.cxp .ck-card .acts{display:flex;gap:8px;align-items:center;white-space:nowrap}
.cxp .ck-badge{font-size:11px;color:var(--faint);border:1px solid var(--line-2);border-radius:999px;padding:2px 9px;font-weight:500}
.cxp .btn.solid{background:var(--mint);border-color:var(--mint);color:var(--ink)} .cxp .btn.solid:hover{filter:brightness(1.05)}
.cxp .ck-depot{color:var(--muted);font-size:13px;margin:12px 0 0;padding:14px 2px 0;border-top:1px solid var(--line)}
.cxp .ck-depot button{color:var(--mint);font-weight:600} .cxp .ck-depot button:hover{text-decoration:underline;text-underline-offset:3px}
.cxp .ck-msg{margin:-4px 0 16px;padding:10px 14px;border:1px solid var(--mint);border-radius:8px;background:var(--panel);font-size:12.5px}
.cxp .ck-msg.err{border-color:var(--rouge)}
/* tuiles « Est-ce que tout tourne ? » */
.cxp .ck-tuiles{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}
.cxp .ck-tuile{padding:14px 15px;border:1px solid var(--line);border-radius:8px;background:var(--panel)}
.cxp .ck-tuile.rouge{border-color:var(--rouge)}
.cxp .ck-tuile .th{display:flex;align-items:center;gap:8px;font-weight:600;font-size:13px}
.cxp .ck-tuile .tl{color:var(--muted);font-size:12px;margin-top:7px;line-height:1.35}
.cxp .ck-tdot{width:8px;height:8px;border-radius:50%;flex:none;background:var(--gris)}
.cxp .ck-tdot.vert{background:var(--mint)} .cxp .ck-tdot.rouge{background:var(--rouge)} .cxp .ck-tdot.violet{background:var(--mauve)} .cxp .ck-tdot.gris{background:var(--gris)} .cxp .ck-tdot.ambre{background:var(--ambre)}
/* RADAR-FIX-2 (Lot D) — carte Radar : pleine largeur sous les 4 tuiles, ambre si capture > 48 h */
.cxp .ck-radar{margin-top:10px}
.cxp .ck-radar.ambre{border-color:var(--ambre)}
.cxp .ck-radar .th{justify-content:flex-start}
.cxp .ck-radar-etat{margin-left:auto;font-size:11.5px;font-weight:600;color:var(--mint)}
.cxp .ck-radar-etat.off{color:var(--ambre)}
/* étapes « Où en est la mise à jour ? » */
/* INJECTION-SOLIDE-1 — les 3 phrases « Où en est la mise à jour ? », au-dessus des étapes. */
.cxp .ck-maj-resume{margin:0 0 14px;padding:12px 15px;border:1px solid var(--line);border-left:3px solid var(--mauve);border-radius:8px;background:var(--panel-2)}
.cxp .ck-maj-resume p{margin:0;font-size:13.5px;line-height:1.5} .cxp .ck-maj-resume p+p{margin-top:5px}
.cxp .ck-etapes{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}
.cxp .ck-etape{padding:14px 15px;border:1px solid var(--line);border-radius:8px;background:var(--panel);display:flex;flex-direction:column;gap:6px;min-height:118px}
.cxp .ck-etape.afaire{border-color:var(--ambre)}
.cxp .ck-etape .no{color:var(--faint);font-size:11px}
.cxp .ck-etape .nm{font-weight:650;font-size:15px}
.cxp .ck-etape .ln{color:var(--muted);font-size:12px;flex:1}
.cxp .ck-etape .fa{font-size:12px;color:var(--mint);display:inline-flex;align-items:center;gap:6px}
.cxp .ck-etape .fa i{width:7px;height:7px;border-radius:50%;background:var(--mint);display:inline-block}
.cxp .ck-etape .fa.todo{color:var(--ambre)} .cxp .ck-etape .fa.todo i{background:var(--ambre)}
.cxp .ck-etape .btn{align-self:flex-start}
.cxp .ck-foot{color:var(--faint);font-size:12px;margin-top:14px}
/* fenêtre « Voir le détail » / confirmations */
.cxp .ck-modal{position:fixed;inset:0;background:rgba(0,0,0,.6);display:flex;align-items:center;justify-content:center;z-index:60;padding:24px}
.cxp .ck-dlg{background:var(--panel);border:1px solid var(--line-2);border-radius:12px;max-width:720px;width:100%;padding:24px}
.cxp .ck-dlg h3{margin:0 0 14px;font-size:18px;display:flex;align-items:center;gap:10px}
.cxp .ck-dlg h3 .x{margin-left:auto;color:var(--muted);font-size:20px}
.cxp .ck-pre{background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:16px;font-family:var(--mono);font-size:12.5px;white-space:pre-wrap;color:var(--text);margin:0 0 16px;max-height:40vh;overflow:auto}
.cxp .ck-dlg .note{color:var(--muted);font-size:13px;margin:0 0 18px;line-height:1.5}
.cxp .ck-dlg .foot{display:flex;gap:10px;justify-content:flex-end}
@media (max-width:1100px){ .cxp .ck-tuiles,.cxp .ck-etapes{grid-template-columns:1fr 1fr} }
@media (max-width:640px){ .cxp .ck-tuiles,.cxp .ck-etapes{grid-template-columns:1fr} }
/* ══ COCKPIT-1 (Lot B) — « L'usine » : 4 colonnes de postes ══ */
.cxp .us-top{display:flex;align-items:baseline;gap:12px;margin:0 0 16px}
.cxp .us-top h2{margin:0;font-size:24px;font-weight:650;letter-spacing:-.02em}
.cxp .us-top .sub{color:var(--muted);font-size:13px}
.cxp .us-leg{display:flex;gap:16px;color:var(--faint);font-size:12px;margin:0 0 16px;flex-wrap:wrap}
.cxp .us-leg i{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:5px;vertical-align:middle}
.cxp .us-cols{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;align-items:start}
.cxp .us-col>h3{margin:0 0 10px;font-size:13px;font-weight:600;color:var(--text);padding:9px 11px;background:var(--panel-2);border-radius:6px}
.cxp .us-poste{padding:11px 13px;border:1px solid var(--line);border-radius:8px;background:var(--panel);margin-bottom:8px}
.cxp .us-poste:hover{border-color:var(--line-2)}
.cxp .us-ph{display:flex;align-items:center;gap:8px}
.cxp .us-dot{width:8px;height:8px;border-radius:50%;flex:none;background:var(--gris)}
.cxp .us-dot.vert{background:var(--mint)} .cxp .us-dot.violet{background:var(--mauve)} .cxp .us-dot.rouge{background:var(--rouge)} .cxp .us-dot.gris{background:var(--gris)}
.cxp .us-poste .nm{font-weight:600;font-size:13px;flex:1}
.cxp .us-poste .hr{color:var(--faint);font-size:11px;white-space:nowrap}
.cxp .us-poste .ro{color:var(--muted);font-size:11.5px;margin-top:6px;line-height:1.4}
.cxp .us-poste .mt{color:var(--faint);font-size:11px;margin-top:7px;display:flex;justify-content:space-between;gap:8px}
.cxp .us-poste .mt .r{color:var(--mint)} .cxp .us-poste .mt .r.rouge{color:var(--rouge)}
.cxp .us-poste .act{margin-top:9px;display:flex;gap:6px;flex-wrap:wrap}
.cxp .us-poste .act .btn{padding:5px 10px;font-size:12px}
.cxp .us-moteur{padding:12px 13px;border:1px solid var(--line-2);border-radius:8px;background:var(--panel);margin-bottom:10px}
.cxp .us-moteur h4{margin:0 0 8px;font-size:13px;font-weight:650}
.cxp .us-step{display:grid;grid-template-columns:18px 1fr auto;gap:2px 8px;font-size:12px;padding:5px 0;border-top:1px solid var(--line)}
.cxp .us-step:first-of-type{border-top:0}
.cxp .us-step .n{color:var(--faint)} .cxp .us-step .s{color:var(--mint);font-size:11px;text-align:right} .cxp .us-step .s.todo{color:var(--ambre)}
.cxp .us-moteur .act{margin-top:10px;display:flex;gap:6px;flex-wrap:wrap} .cxp .us-moteur .act .btn{padding:5px 10px;font-size:12px}
.cxp .us-geles{margin-top:22px;padding:14px 16px;border:1px dashed var(--line-2);border-radius:8px;color:var(--muted);font-size:12.5px;display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.cxp .us-geles b{color:var(--text)} .cxp .us-geles .g{color:var(--faint)}
@media (max-width:1100px){ .cxp .us-cols{grid-template-columns:1fr 1fr} }
@media (max-width:640px){ .cxp .us-cols{grid-template-columns:1fr} }
/* ══ COCKPIT-1 (Lot D) — le bandeau de propagation du Circuit ══ */
.cxp .cx-prop{border:1px solid var(--line-2);border-radius:8px;background:var(--panel);padding:14px 16px;margin:0 0 16px}
.cxp .cx-prop.retard{border-color:var(--ambre)}
.cxp .cx-prop-h{display:flex;align-items:center;justify-content:space-between;gap:12px}
.cxp .cx-prop-h b{font-size:15px}
.cxp .cx-prop-h .st{color:var(--muted);font-size:12.5px} .cxp .cx-prop-h .st.ambre{color:var(--ambre)} .cxp .cx-prop-h .st.rouge{color:var(--rouge)} .cxp .cx-prop-h .st.gris{color:var(--muted)} .cxp .cx-prop-h .st.mauve{color:var(--mauve)}
.cxp .cx-prop-g{display:flex;gap:30px;margin:11px 0 9px}
.cxp .cx-prop-g .l{color:var(--faint);font-size:11px;display:block} .cxp .cx-prop-g .v{font-weight:600;font-size:13px}
.cxp .cx-prop-rob{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:9px}
.cxp .cx-prop-rob .chip.retard{border-color:var(--ambre);color:var(--ambre)}
.cxp .cx-prop-rob .chip.ajour{border-color:var(--line-2);color:var(--muted)}
.cxp .cx-prop-note{color:var(--muted);font-size:12.5px;line-height:1.4}
/* COCKPIT-1 (Lot E) — étiquette des deux rangées de filtres du Journal (Famille / Geste) */
.cxp .jf-lab{color:var(--faint);font-size:11px;margin-right:6px;align-self:center;text-transform:uppercase;letter-spacing:.04em}
.cxp .jf-fam{margin-bottom:6px}
@media (max-width:1100px){ .cxp .diagram{grid-template-columns:1fr;column-gap:0} .cxp .diagram svg{display:none} .cxp .pump{position:static;margin:12px 0} .cxp .dg{grid-template-columns:1fr} .cxp .kpis{grid-template-columns:1fr 1fr} .cxp .jl{grid-template-columns:1fr 1fr} .cxp .controles{grid-template-columns:1fr} }
`
