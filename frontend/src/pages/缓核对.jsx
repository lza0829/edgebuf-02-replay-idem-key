import React, { useEffect, useState } from "react";
import { api } from "../api.js";

export default function 缓核对() {
  const [k, setK] = useState(null);
  const [错, set错] = useState("");
  const 刷 = () => api("/api/缓核对").then(setK).catch((e) => set错(e.message));
  useEffect(() => { 刷(); }, []);
  const 半截 = async () => {
    set错("");
    try {
      await api("/api/半截清缓", { method: "POST", body: "{}" });
      刷();
    } catch (e) { set错(e.message); }
  };
  return (
    <div className="卡">
      <h2>缓核对 · 幂等核证</h2>
      <div className="行">
        <button className="珀" onClick={刷}>再核一次</button>
        <button className="次" onClick={半截}>半截清缓</button>
      </div>
      {错 && <div className="错">{错}</div>}
      {k && (
        <>
          <ul className="徽">
            <li><b>{k.核对位}</b><span>核对位</span></li>
            <li><b className={k.幂等核对 === "通过" ? "绿" : "红"}>{k.幂等核对}</b><span>幂等核对</span></li>
            <li><b>{k.云落行}</b><span>云落行</span></li>
            <li><b className={k.半写键 ? "红" : ""}>{k.半写键}</b><span>半写键</span></li>
            <li><b className={k.无印云落 ? "红" : ""}>{k.无印云落}</b><span>无印云落</span></li>
            <li><b className={k.同窗多印 ? "红" : ""}>{k.同窗多印}</b><span>同窗多印</span></li>
            <li><b className={k.云落重帧 ? "红" : ""}>{k.云落重帧}</b><span>云落重帧</span></li>
            <li><b className={k.摘要不符 ? "红" : ""}>{k.摘要不符}</b><span>摘要不符</span></li>
            <li><b className={k.落号失迹 ? "红" : ""}>{k.落号失迹}</b><span>落号失迹</span></li>
            <li><b>{String(k.半截脏)}</b><span>半截脏</span></li>
          </ul>
          <h2>键行（请求键 · 合并键 · 窗号）</h2>
          <table>
            <thead>
              <tr><th>请求键</th><th>合并键</th><th>窗号</th><th>态</th><th>落号摘要</th><th>落数</th></tr>
            </thead>
            <tbody>
              {(k.键行 || []).map((r, i) => (
                <tr key={i} className={r.态 === "封印" || r.态 === "无键" ? "绿" : "红"}>
                  <td>{r.请求键 || "（无键旧路径）"}</td>
                  <td>{r.合并键}</td>
                  <td>{r.窗号}</td>
                  <td>{r.态}</td>
                  <td>{r.落号摘要}</td>
                  <td>{r.落数}</td>
                </tr>
              ))}
              {(!k.键行 || k.键行.length === 0) && <tr><td colSpan={6}>无封印行</td></tr>}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}
