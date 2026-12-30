(() => {
  "use strict";
  const $ = selector => document.querySelector(selector);
  const tr = (en, cn) => document.documentElement.lang === "en" ? en : cn;
  const fmt = n => n.toLocaleString("en-US");
  // The template contains escaped JSON, not executable markup.
  const data = JSON.parse($("#dataset").content.textContent);
  const {labels, papers, citations, annual, cooccurrence} = data;
  const size = labels.length;
  function node(tag, text, css) {
    const el = document.createElement(tag);
    if (text != null) el.textContent = text;
    if (css) el.className = css;
    return el;
  }
  function btn(label, action, css) {
    const el = node("button", label, css);
    el.type = "button";
    el.addEventListener("click", action);
    return el;
  }
  function paperRow(work) {
    const item = node("li");
    const title = node("b", work.title);
    title.title = work.title;
    title.tabIndex=0;
    const link = node("a", (work.doi || work.id) + " ↗");
    link.href = work.doi ?
      "https://doi.org/" + work.doi.split("/").map(encodeURIComponent).join("/") :
      "https://openalex.org/" + encodeURIComponent(work.id);
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    item.append(title, node("small", work.year || "—"), link);
    return item;
  }
  function matches(i,j) {
    const box = $("#matches");
    const a = labels[i], b = labels[j];
    const hits = papers.filter(p => p.tags.includes(a) && p.tags.includes(b));
    let selected = hits, count = hits.length;
    const pageSize = 3;
    box.replaceChildren(node("div", fmt(count) + tr(" matching works"," 篇匹配文献"), "eyebrow"),
        node("h3", i === j ? a : a + "  ×  " + b));
    if (!count) {
      box.append(node("p", tr("No matching titles in this sample.", "这批题录中没有匹配的标题。")));
      return;
    }
    if (count > 3) {
      const filter = node("input");
      filter.type="search";
      filter.placeholder=tr("Filter by title, year or DOI","输入题名、年份或 DOI 筛选");
      filter.setAttribute("aria-label", filter.placeholder);
      filter.autocomplete="off";
      filter.addEventListener("input",()=>{
        const needle=filter.value.trim().toLowerCase();
        selected=hits.filter(work=>[work.title,work.doi,work.year,work.id]
          .some(value=>String(value || "").toLowerCase().includes(needle)));
        count=selected.length;
        show(0);
      });
      box.append(filter);
    }
    const list = node("ol");
    const controls = node("div",null,"pager");
    const status = node("span");
    let page = 0;
    const back = btn("←",() => show(page-1));
    const next = btn("→",() => show(page+1));
    back.setAttribute("aria-label",tr("Previous papers","上一组论文"));
    next.setAttribute("aria-label",tr("Next papers","下一组论文"));
    const save = btn(tr("Save IDs","导出编号"), () => {
      const ids = selected.map(p => p.doi || p.id).join("\n") + "\n";
      const a=document.createElement("a");
      a.download="paper-ids-" + (i+1) + "-" + (j+1) + ".txt";
      a.href=URL.createObjectURL(new Blob([ids],{type:"text/plain;charset=utf-8"}));
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 5000);
    });
    save.title=tr("Save DOI or OpenAlex ID for filtered papers","保存筛选结果中的 DOI 或 OpenAlex ID");
    controls.append(status,save,back,next);
    box.append(list,controls);
    function show(n) {
      page = n;
      const start = n * pageSize, end = Math.min(count,start + pageSize);
      list.replaceChildren(...selected.slice(start,end).map(paperRow));
      status.textContent = (start+1) + "–" + end + " / " + fmt(count);
      if(!count) status.textContent=tr("No matches","未找到");
      save.disabled = !count;
      back.disabled = page === 0;
      next.disabled = end === count;
    }
    show(0);
  }
  function direction(i,j) {
    const box = $("#directions");
    const forward = citations[i*size+j].edges, reverse = citations[j*size+i].edges;
    const largest = Math.max(forward,reverse,1);
    box.replaceChildren(node("div",i===j ? tr("Within topic","主题内引用") : tr("Both directions","双向对照"),"eyebrow"));
    function bar(a,b,count) {
      const title = node("h3",a + " → " + b);
      const value = node("strong",fmt(count));
      const bg = node("div",null,"comparison");
      const fg = node("i");
      fg.style.width=(count/largest*100)+"%";
      bg.append(fg);
      box.append(title,value,bg);
    }
    bar(labels[i],labels[j],forward);
    if(i!==j) bar(labels[j],labels[i],reverse);
    box.append(node("p",tr("Each bar counts citing → cited paper pairs in this sample.",
                           "数字为样本中从左侧主题引用右侧主题的论文对数。")));
  }
  function matrix(id, values, field, select) {
    const grid = $(id);
    if(!grid) return;
    const cells = Array.from(grid.querySelectorAll("button"));
    function activate(cell) {
      for (const c of cells) c.setAttribute("aria-pressed", String(c === cell));
      select(Number(cell.dataset.row),Number(cell.dataset.col));
    }
    let best = 1;
    cells.forEach((cell,k) => {
      if (k % (size+1) && values[k][field] > values[best][field]) best=k;
      cell.addEventListener("click",()=>activate(cell));
    });
    if (values[best][field] === 0) {
      best=values.reduce((idx,row,k)=>row[field]>values[idx][field]?k:idx,0);
    }
    activate(cells[best]);
  }
  function trend() {
    const chart = $("#trend");
    if(!annual.length) return;
    const controls = node("div",null,"controls");
    const chooser = node("select");
    chooser.setAttribute("aria-label",tr("Trend topic","趋势主题"));
    labels.forEach((name,i) => chooser.add(new Option(name,String(i))));
    const years = annual.length / size;
    let metric = "share", period = Math.min(12,years);
    const share = btn(tr("Share","占比"),()=>{metric="share"; draw();},"toggle");
    const count = btn(tr("Count","篇数"),()=>{metric="hits"; draw();},"toggle");
    const range = btn("",()=>{period=period===years?12:years;draw();},"toggle");
    range.hidden = years <= 12;
    controls.append(chooser,share,count,range);
    const wrap = node("div",null,"chart");
    const note = node("div",null,"readout");
    note.setAttribute("aria-live","polite");
    const key = node("div",null,"bar-key");
    chart.append(controls,key,wrap,note);
    function draw() {
      const byShare = metric === "share";
      share.setAttribute("aria-pressed",String(byShare));
      count.setAttribute("aria-pressed",String(!byShare));
      range.textContent = period === years ? tr("Last 12 years","近 12 年") : tr("All years","全部年份");
      const topic = Number(chooser.value);
      const rows = annual.filter((row,i)=>i%size===topic).slice(-period);
      const top = rows.reduce((n,r)=>Math.max(n,r[metric]||0),0)||1;
      key.replaceChildren(node("b", rows[0].year + " – " + rows[rows.length-1].year),
          node("span",tr("Stripes · incomplete year","斜纹 · 不完整年份")));
      const group = node("div",null,"columns");
      wrap.classList.toggle("long",period>12);
      group.style.minWidth = Math.min(period, 10000)*60 + "px";
      wrap.replaceChildren(group);
      let chosen=null;
      function read(b,desc) {
        if(chosen) chosen.setAttribute("aria-pressed","false");
        chosen=b;
        b.setAttribute("aria-pressed","true");
        note.textContent = desc;
      }
      const pct = value => value == null ? "—" : value > 0 && value < .001 ? "<0.1%" : (value*100).toFixed(1)+"%";
      for (const row of rows) {
        const flags=[];
        if (row.incomplete) flags.push(tr("Incomplete","年份不完整"));
        if (row.small) flags.push(tr("Small sample","小样本"));
        if (row.low_hits && row.denominator) flags.push(tr("Under 5 hits","命中不足 5 篇"));
        const desc = [labels[topic],String(row.year),
          row.denominator ? fmt(row.hits)+" / "+fmt(row.denominator)+" ("+pct(row.share)+")" : tr("No sample","无样本"),
          ...flags].join(" · ");
        const value = !row.denominator ? "—" : (byShare ? pct(row.share) : fmt(row.hits))+(row.low_hits?"*":"");
        const bar = node("i",null,row.incomplete?"partial":"");
        bar.style.height = Math.round((row[metric]||0)/top*155)+"px";
        const b = btn(null,()=>read(b,desc));
        b.setAttribute("aria-label",desc);
        b.setAttribute("aria-pressed","false");
        b.title=desc;
        b.append(node("small", value),bar,node("span",String(row.year)));
        b.addEventListener("focus",()=>read(b,desc));
        b.addEventListener("mouseenter",()=>read(b,desc));
        group.append(b);
        if (!chosen || (!row.incomplete && row.denominator)) read(b,desc);
      }
      wrap.scrollLeft=wrap.scrollWidth;
    }
    chooser.addEventListener("change",draw);
    draw();
  }
  matrix("#heat",cooccurrence,"papers",matches);
  matrix("#flow",citations,"edges",direction);
  trend();
  $("#print").addEventListener("click",()=>window.print());
  document.body.classList.add("ready");
})();
