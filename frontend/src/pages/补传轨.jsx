import React, { useEffect, useState } from "react";
import { api } from "../api.js";

export default function 补传轨() {
  const [窗, set窗] = useState([]);
  const [云, set云] = useState([]);
  const [印, set印] = useState([]);
  const [键, set键] = useState("RPL-K1");
  const [回声, set回声] = useState(null);
  const [错, set错] = useState("");
  const 刷 = async () => {
    set窗(await api("/api/列表/补传轨"));
    set云(await api("/api/列表/云落册"));
    set印(await api("/api/合并键封印"));
  };
  useEffect(() => { 刷().catch((e) => set错(e.message)); }, []);

  const 跑 = async (path, body = {}) => {
    set错("");
    set回声(null);
    try {
      const r = await api(path, { method: "POST", body: JSON.stringify(body) });
      if (r && r.合并键) set回声(r);
      await 刷();
    } catch (e) { set错(e.message); }
  };

  // 同请求键下云落批数大于一即红：按请求键归并，出现多条封印即异常
  const 键批数 = {};
  印.forEach((r) => { 键批数[r.请求键] = (键批数[r.请求键] || 0) + 1; });
  const 多批 = Object.entries(键批数).filter(([, n]) => n > 1);
  const 半写 = 印.filter((r) => r.态 === "半写");

  const colsW = 窗[0] ? Object.keys(窗[0]) : [];
  const colsC = 云[0] ? Object.keys(云[0]) : [];
  const colsS = 印[0] ? Object.keys(印[0]) : [];
  return (
    <div className="卡">
      <h2>补传轨 · 同键冲补</h2>
      <div className="行">
        <button className="珀" onClick={() => 跑("/api/开补传窗")}>开补传窗</button>
        <input
          value={键}
          onChange={(e) => set键(e.target.value)}
          placeholder="请求键 RPL-K1"
        />
        <button onClick={() => 跑("/api/冲补一截", { 请求键: 键 })}>
          同键冲补一截
        </button>
        <button className="次" onClick={() => 刷().catch((e) => set错(e.message))}>刷新</button>
      </div>
      <p className="次" style={{ fontSize: 12 }}>
        合并键由服务端封印（前缀「补并」），禁止手填；同请求键同开窗只汇成一批云落。
      </p>
      {错 && <div className="错">{错}</div>}
      {回声 && (
        <ul className="徽">
          <li><b>{回声.重放 ? "重放回声" : "首打"}</b><span>态</span></li>
          <li><b>{回声.合并键}</b><span>合并键</span></li>
          <li><b>{回声.窗号}</b><span>窗号</span></li>
          <li><b>{回声.落号摘要}</b><span>落号集合摘要</span></li>
          <li><b>{回声.落数}</b><span>落数</span></li>
        </ul>
      )}
      {多批.length > 0 && (
        <div className="错">同键云落批数大于一：{多批.map(([k, n]) => `${k}×${n}`).join("，")}</div>
      )}
      {半写.length > 0 && (
        <div className="错">合并键半写未提交：{半写.map((r) => r.请求键).join("，")}（拉起禁第二批）</div>
      )}

      <h2>合并键封印（轨侧）</h2>
      <table>
        <thead><tr>{colsS.map((c) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>
          {印.map((r, i) => (
            <tr key={i} className={r.态 === "封印" ? "绿" : "红"}>
              {colsS.map((c) => <td key={c}>{String(r[c])}</td>)}
            </tr>
          ))}
          {印.length === 0 && <tr><td>无封印</td></tr>}
        </tbody>
      </table>

      <h2>补传窗</h2>
      <table>
        <thead><tr>{colsW.map((c) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>
          {窗.map((r, i) => (
            <tr key={i}>{colsW.map((c) => <td key={c}>{String(r[c])}</td>)}</tr>
          ))}
        </tbody>
      </table>

      <h2>云落册</h2>
      <table>
        <thead><tr>{colsC.map((c) => <th key={c}>{c}</th>)}</tr></thead>
        <tbody>
          {云.map((r, i) => (
            <tr key={i}>{colsC.map((c) => <td key={c}>{String(r[c])}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
