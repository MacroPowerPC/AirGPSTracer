#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Air780EGG GPS 记录接收服务 (Flask)"""
import csv
import functools
import html
import io
import json
import math
import os
import sqlite3
import threading
import time
from datetime import datetime, timezone, timedelta

from flask import Flask, request, jsonify, Response, send_from_directory

app = Flask(__name__)

TOKEN    = os.environ.get("GPS_TOKEN", "change-me-token")
DB_PATH  = os.environ.get("GPS_DB", "gps.db")
LOG_PATH = os.environ.get("GPS_LOG", "gps_records.log")
DIAG_LOG_PATH = os.environ.get("GPS_DIAG_LOG", "device_diag.log")
MAX_BODY = 1024 * 1024
VIEW_USER = os.environ.get("GPS_VIEW_USER", "admin")
VIEW_PASS = os.environ.get("GPS_VIEW_PASS", "changeme")
LATEST_STATUS = {}
LAST_DIAG_SEEN = {"boots": None, "rst": None}
STATUS_LOCK = threading.Lock()
DIAG_LOCK = threading.Lock()
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")


def check_auth():
    a = request.authorization
    return a is not None and a.username == VIEW_USER and a.password == VIEW_PASS


def auth_required(f):
    @functools.wraps(f)
    def wrapper(*args, **kwargs):
        if not check_auth():
            return Response("Authentication required", 401,
                            {"WWW-Authenticate": 'Basic realm="GPS Viewer"'})
        return f(*args, **kwargs)
    return wrapper

VIEW_HTML = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>GPS 记录查看</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="/static/leaflet.css" />
<script src="/static/leaflet.js"></script>
<style>
body{font-family:-apple-system,sans-serif;margin:0}
#map{height:52vh;width:100%}
.bar{background:#2c3e50;color:#fff;padding:10px 14px;font-size:15px}
.bar button{margin-left:10px;padding:4px 10px;cursor:pointer}
.bar a.dl{margin-left:8px;padding:4px 10px;background:#fff;color:#2c3e50;border:1px solid #bdc3c7;
  border-radius:3px;text-decoration:none;font-size:13px}
.bar a.dl:hover{background:#ecf0f1}
#wrap{padding:10px}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{border:1px solid #ddd;padding:4px 8px}
th{background:#f0f0f0;text-align:left}
tr{cursor:pointer}
tr.sel{background:#fff3cd}
.num{font-family:monospace}
#ctrl{background:#34495e;color:#fff;padding:8px 14px;font-size:13px;display:flex;
      flex-wrap:wrap;gap:10px;align-items:center}
#ctrl label{display:inline-flex;align-items:center;gap:5px;white-space:nowrap}
#ctrl select,#ctrl input[type=range]{font-size:13px}
#ctrl .grp{padding:3px 9px;border:1px solid #5d6d7e;border-radius:4px;background:#2c3e50}
#tlab{font-family:monospace;font-size:12px;background:#2c3e50;padding:3px 9px;border-radius:4px;
      white-space:nowrap}
/* 单条时间轴 + 两个滑块(起点/终点) */
#tspan{flex:1 1 260px;min-width:180px;position:relative;height:28px;
       display:flex;align-items:center;background:#2c3e50;border-radius:4px;padding:0 14px}
#tspan .rail{position:absolute;left:8px;right:8px;top:50%;height:4px;margin-top:-2px;
             background:#5d6d7e;border-radius:2px;pointer-events:none}
#tspan .fill{position:absolute;top:50%;height:4px;margin-top:-2px;
             background:#f39c12;border-radius:2px;pointer-events:none}
#tspan input[type=range]{position:absolute;left:8px;right:8px;top:0;width:calc(100% - 16px);
       height:100%;margin:0;background:none;pointer-events:none;-webkit-appearance:none;appearance:none}
#tspan input[type=range]::-webkit-slider-runnable-track{height:100%;background:none;border:none}
#tspan input[type=range]::-moz-range-track{height:100%;background:none;border:none}
#tspan input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;pointer-events:auto;
       width:16px;height:16px;border-radius:50%;background:#fff;border:2px solid #f39c12;
       cursor:grab;box-shadow:0 1px 3px rgba(0,0,0,.4)}
#tspan input[type=range]::-webkit-slider-thumb:active{cursor:grabbing}
#tspan input[type=range]::-moz-range-thumb{pointer-events:auto;width:14px;height:14px;
       border-radius:50%;background:#fff;border:2px solid #f39c12;cursor:grab;box-shadow:0 1px 3px rgba(0,0,0,.4)}
#tspan input[type=range]#tFrom{z-index:2}
#tspan input[type=range]#tTo{z-index:3}
#pager{display:flex;align-items:center;gap:8px;padding:8px 10px;font-size:13px;flex-wrap:wrap}
#pager button{padding:5px 12px;cursor:pointer}
#pager button:disabled{opacity:.4;cursor:default}
#pager .info{font-family:monospace;margin:0 6px}
</style>
</head>
<body>
<div class="bar">GPS 记录查看 <button onclick="refreshAll()">刷新</button>
  <span style="margin-left:14px">导出：</span>
  <a class="dl" href="/download.kml" title="平滑曲线，只画一条线">KML 曲线</a>
  <a class="dl" href="/download.kml?pts=1" title="曲线上额外标注每个上报点">KML 带点</a>
  <a class="dl" href="/download.gpx">GPX</a>
  <a class="dl" href="/download.csv">CSV</a>
  <a class="dl" href="/export">NMEA 原始</a>
  <a class="dl" href="/diag" target="_blank" id="diagLink" title="查看设备自愈重启与异常日志">诊断日志</a>
  <span id="cnt"></span> <span id="st" style="margin-left:12px;font-size:13px;opacity:.95"></span></div>
<div id="ctrl">
  <span class="grp">轨迹时段
    <select id="trRange" onchange="onRangeChange()">
      <option value="0" selected>全部（最初 → 现在）</option>
      <option value="1">近 1 小时</option>
      <option value="6">近 6 小时</option>
      <option value="24">近 24 小时</option>
      <option value="72">近 3 天</option>
      <option value="168">近 7 天</option>
      <option value="custom">自定义</option>
    </select>
  </span>
  <span id="tspan">
    <span class="rail"></span>
    <span class="fill" id="tFill"></span>
    <input type="range" id="tFrom" min="0" max="1000" value="0" oninput="onSlider('from')">
    <input type="range" id="tTo" min="0" max="1000" value="1000" oninput="onSlider('to')">
  </span>
  <span id="tlab">--</span>
  <span class="grp">轨迹点数 <span id="trCnt">0</span></span>
</div>
<div id="map"></div>
<div id="pager">
  <button id="btnFirst" onclick="gotoPage(1)">« 首页</button>
  <button id="btnPrev" onclick="gotoPage(page-1)">‹ 上一页</button>
  <span class="info" id="pgInfo">-</span>
  <button id="btnNext" onclick="gotoPage(page+1)">下一页 ›</button>
  <button id="btnLast" onclick="gotoPage(totalPages())">末页 »</button>
  <label style="margin-left:14px">每页
    <select id="pageSize" onchange="onPageSizeChange()">
      <option value="20" selected>20</option>
      <option value="50">50</option>
      <option value="100">100</option>
    </select> 条
  </label>
</div>
<div id="wrap"><table><thead><tr><th>#</th><th>记录时间</th><th>北京时间</th><th>纬度</th><th>经度</th><th>海拔m</th><th>速度kn</th><th>卫星</th></tr></thead><tbody id="rows"></tbody></table></div>
<script>
var map=L.map('map').setView([31.2304,121.4737],12);
L.Icon.Default.imagePath='/static/images/';
L.tileLayer('https://webrd0{s}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}',{subdomains:['1','2','3','4'],maxZoom:18}).addTo(map);
var line=L.polyline([],{color:'#e74c3c',weight:3}).addTo(map);
var lastMarker=null;
var recsCache=[];
function wgs2gcj(lat,lon){var a=6378245.0,ee=0.00669342162296594323;if(lon<72.004||lon>137.8347||lat<0.8293||lat>55.8271)return[lat,lon];var x=lon-105.0,y=lat-35.0;var dLat=-100.0+2.0*x+3.0*y+0.2*y*y+0.1*x*y+0.2*Math.sqrt(Math.abs(x));dLat+=(20.0*Math.sin(6.0*x*Math.PI)+20.0*Math.sin(2.0*x*Math.PI))*2.0/3.0;dLat+=(20.0*Math.sin(y*Math.PI)+40.0*Math.sin(y/3.0*Math.PI))*2.0/3.0;dLat+=(160.0*Math.sin(y/12.0*Math.PI)+320.0*Math.sin(y*Math.PI/30.0))*2.0/3.0;var dLon=300.0+x+2.0*y+0.1*x*x+0.1*x*y+0.1*Math.sqrt(Math.abs(x));dLon+=(20.0*Math.sin(6.0*x*Math.PI)+20.0*Math.sin(2.0*x*Math.PI))*2.0/3.0;dLon+=(20.0*Math.sin(x*Math.PI)+40.0*Math.sin(x/3.0*Math.PI))*2.0/3.0;dLon+=(150.0*Math.sin(x/12.0*Math.PI)+300.0*Math.sin(x/30.0*Math.PI))*2.0/3.0;var radLat=lat/180.0*Math.PI,magic=Math.sin(radLat);magic=1-ee*magic*magic;var sqrtMagic=Math.sqrt(magic);dLat=(dLat*180.0)/((a*(1-ee))/(magic*sqrtMagic)*Math.PI);dLon=(dLon*180.0)/(a/sqrtMagic*Math.cos(radLat)*Math.PI);return[lat+dLat,lon+dLon];}
function beijingTime(unix){ if(!unix) return ''; var d=new Date((unix+28800)*1000); function p(n){return (n<10?'0':'')+n;} return d.getUTCFullYear()+'-'+p(d.getUTCMonth()+1)+'-'+p(d.getUTCDate())+' '+p(d.getUTCHours())+':'+p(d.getUTCMinutes())+':'+p(d.getUTCSeconds()); }
function selectByIndex(i){
  var x=recsCache[i];
  if(!x) return;
  var rows=document.querySelectorAll('#rows tr');
  for(var k=0;k<rows.length;k++){ rows[k].className=(k===i)?'sel':''; }
  if(x.lat&&x.lon){
    var g=wgs2gcj(x.lat,x.lon);
    var latlng=[g[0],g[1]];
    if(lastMarker) map.removeLayer(lastMarker);
    lastMarker=L.marker(latlng).addTo(map).bindPopup((x.ts||'')+'<br>'+beijingTime(x.unix));
    map.panTo(latlng);
  }
}
var PAGE_SIZE = 20;      // 每页条数(20/50/100)
var page = 1;            // 当前页(1 起)
var total = 0;           // 记录总数
var recsCache = [];      // 当前页记录
var tMin = 0, tMax = 1;  // 全部记录的时间范围(秒), 只用于「近 N 小时」换算
var nPts = 0;            // 有定位点的记录条数 = 滑条横轴总长(序号 0 ~ nPts-1)
var axTimes = [];        // 整条序号轴每格的 unix 时刻, 用于把序号换成显示时间
var trackSeq = 0;        // 轨迹请求序号, 用于丢弃过期响应
var customFrom = 0, customTo = 1000;  // 自定义时段(滑条 0~1000)
var tReady = false;      // 时间轴是否已按 /meta 初始化

function totalPages(){ return Math.max(1, Math.ceil(total / PAGE_SIZE)); }

// 时间格式化: 给定 unix 秒, 输出北京时间 YYYY-MM-DD HH:MM:SS
function fmtLocal(unix){
  if(!unix) return '--';
  var d = new Date((unix + 28800) * 1000);
  function p(n){ return (n<10?'0':'')+n; }
  return d.getUTCFullYear()+'-'+p(d.getUTCMonth()+1)+'-'+p(d.getUTCDate())+' '
        +p(d.getUTCHours())+':'+p(d.getUTCMinutes())+':'+p(d.getUTCSeconds());
}

// ---- 轨迹时间轴(横轴 = 上报记录序号, 不是时间) ----
// 为什么按序号: 停车、停机时时间轴上会留一大片"没有新位置"的空白, 拖动感觉很卡;
// 按记录条数均分, 每条上报占同样宽度, 滑块一小步就对应一条报文.
function slider2idx(v, lo, hi){
  if(nPts <= 0) return 0;
  var last = Math.max(0, nPts - 1);
  var i = Math.round(v / 1000 * last);
  if(lo != null && i < lo) i = lo;
  if(hi != null && i > hi) i = hi;
  return i;
}
function idx2slider(i){
  var last = Math.max(1, nPts - 1);
  return Math.max(0, Math.min(1000, Math.round(i / last * 1000)));
}
// 序号 -> 显示用 unix. axTimes 覆盖整条序号轴(由 /axmap 一次性取回)
function idx2unix(i){
  if(axTimes.length === 0) return null;
  if(i < 0) i = 0;
  if(i >= axTimes.length) i = axTimes.length - 1;
  return axTimes[i];
}
function setSliders(f, t){
  document.getElementById('tFrom').value = f;
  document.getElementById('tTo').value   = t;
  customFrom = f; customTo = t;
  updateTlab();
}
// 两个滑块共处一条轨道: 拖起点别越过终点, 拖终点别越过起点
function onSlider(which){
  var ef = document.getElementById('tFrom');
  var et = document.getElementById('tTo');
  var f = parseInt(ef.value, 10), t = parseInt(et.value, 10);
  // 夹紧: 拖起点超过终点时, 由起点推着终点走; 拖终点低于起点时, 由终点推着起点走.
  // 这样两个手柄贴在一起时也能各自分开, 不会出现"粘死拖不动".
  if(which === 'from' && f > t){ t = f; et.value = t; }
  if(which === 'to'   && t < f){ f = t; ef.value = f; }
  // 滑块重叠时调整层级: 让没在拖的那个压在上面, 便于下一次单独抓取
  if(f === t){ 
    if(which === 'from'){ et.style.zIndex = 4; ef.style.zIndex = 3; }
    else { ef.style.zIndex = 4; et.style.zIndex = 3; }
  } else { ef.style.zIndex = 2; et.style.zIndex = 3; }
  document.getElementById('trRange').value = 'custom';
  customFrom = f; customTo = t;
  updateTlab();
  loadTrack();
}

function updateTlab(){
  var f = parseInt(document.getElementById('tFrom').value, 10);
  var t = parseInt(document.getElementById('tTo').value, 10);
  var i0 = slider2idx(f), i1 = slider2idx(t);
  var u0 = idx2unix(i0), u1 = idx2unix(i1);
  document.getElementById('tlab').textContent =
    (u0 == null ? '加载中…' : fmtLocal(u0) + '  →  ' + fmtLocal(u1));
  // 橙色选中段
  var fill = document.getElementById('tFill');
  fill.style.left  = 'calc(8px + (100% - 16px) * ' + (f / 1000) + ')';
  fill.style.width = 'calc((100% - 16px) * ' + ((t - f) / 1000) + ')';
}

function onRangeChange(){
  var v = document.getElementById('trRange').value;
  if(v === 'custom'){ updateTlab(); loadTrack(); return; }
  var hours = parseInt(v, 10);
  if(hours === 0){   // 全部: 最初一条记录 → 现在
    setSliders(0, 1000);
  }else{
    // 「近 N 小时」: 先问后端该时段之前有多少条定位记录, 换算成序号
    var startU = tMax - hours * 3600;
    var seq = ++trackSeq;
    fetch('/track?from=' + startU + '&to=' + tMax)
      .then(function(r){ return r.json(); })
      .then(function(d){
        if(seq !== trackSeq) return;
        var skip = d.n || 0;
        var i0 = Math.max(0, nPts - skip);
        setSliders(idx2slider(i0), 1000);
        loadTrack();
      })
      .catch(function(){ setSliders(0, 1000); loadTrack(); });
    return;
  }
  loadTrack();
}

function loadTrack(){
  var f = parseInt(document.getElementById('tFrom').value, 10);
  var t = parseInt(document.getElementById('tTo').value, 10);
  var i0 = slider2idx(f), i1 = slider2idx(t);
  var seq = ++trackSeq;          // 快速拖动会连发多次, 只认最后一次的结果
  fetch('/track?i0=' + i0 + '&i1=' + i1)
    .then(function(r){ return r.json(); })
    .then(function(d){
      if(seq !== trackSeq) return;
      var pts = [], lls = [];
      var arr = d.points || [];
      document.getElementById('trCnt').textContent = arr.length;
      for(var i=0;i<arr.length;i++){
        if(arr[i].lat != null && arr[i].lon != null){
          var g = wgs2gcj(arr[i].lat, arr[i].lon);
          lls.push([g[0], g[1]]);
        }
      }
      line.setLatLngs(lls);
      if(lls.length){ map.fitBounds(line.getBounds()); }
      else { document.getElementById('trCnt').textContent = '0（该时段无定位点）'; }
      updateTlab();
    })
    .catch(function(){});
}

// ---- 分页列表 ----
function gotoPage(p){
  var tp = totalPages();
  if(p < 1) p = 1;
  if(p > tp) p = tp;
  page = p;
  loadRecords();
}

function onPageSizeChange(){
  PAGE_SIZE = parseInt(document.getElementById('pageSize').value, 10) || 20;
  page = 1;
  loadRecords();
}

function refreshAll(){
  Promise.all([
    fetch('/meta').then(function(r){ return r.json(); }),
    fetch('/axmap').then(function(r){ return r.json(); })
  ]).then(function(res){
    var m = res[0], a = res[1];
    if(m && m.min_unix != null){ tMin = m.min_unix; tMax = m.max_unix; }
    else { tMin = 0; tMax = 1; }
    nPts = m && m.npts ? m.npts : 0;
    axTimes = (a && a.times) ? a.times : [];
    if(nPts !== axTimes.length) nPts = axTimes.length;   // 两处口径不一致时以轴长为准
    // 时间轴就绪后再按当前时段选择换算滑条位置, 最后才画轨迹
    // 点「刷新」保留用户已选时段, 只有首次加载才落到「全部」
    if(!tReady){ setSliders(0, 1000); tReady = true; }
    onRangeChange();
    loadRecords();
  }).catch(function(){ loadRecords(); });
}

function loadRecords(){
  fetch('/records?page=' + page + '&size=' + PAGE_SIZE)
    .then(function(r){ return r.json(); })
    .then(function(d){
      recsCache = d.records || [];
      total = d.total || 0;
      if(d.min_unix != null && tMax <= 1){ tMin = d.min_unix; tMax = d.max_unix; updateTlab(); }
      document.getElementById('cnt').textContent = '共 ' + total + ' 条';
      var tbody = document.getElementById('rows');
      tbody.innerHTML = '';
      for(var i=0;i<recsCache.length;i++){
        var x = recsCache[i];
        var tr = document.createElement('tr');
        tr.setAttribute('data-idx', i);
        tr.innerHTML = '<td>'+x.id+'</td>'
          +'<td>'+(x.ts||'')+'</td>'
          +'<td>'+beijingTime(x.unix)+'</td>'
          +'<td class="num">'+(x.lat!=null?x.lat.toFixed(6):'')+'</td>'
          +'<td class="num">'+(x.lon!=null?x.lon.toFixed(6):'')+'</td>'
          +'<td class="num">'+(x.alt!=null?x.alt.toFixed(1):'')+'</td>'
          +'<td class="num">'+(x.speed!=null?x.speed.toFixed(1):'')+'</td>'
          +'<td>'+(x.sats||'')+'</td>';
        tr.onclick = function(){ selectByIndex(parseInt(this.getAttribute('data-idx'))); };
        tbody.appendChild(tr);
      }
      var tp = totalPages();
      document.getElementById('pgInfo').textContent =
        '第 ' + page + ' / ' + tp + ' 页';
      document.getElementById('btnFirst').disabled = (page <= 1);
      document.getElementById('btnPrev').disabled  = (page <= 1);
      document.getElementById('btnNext').disabled  = (page >= tp);
      document.getElementById('btnLast').disabled  = (page >= tp);
      if(recsCache.length > 0){ selectByIndex(0); }
    })
    .catch(function(){});
}

refreshAll();
function loadStatus(){
  fetch('/status').then(function(r){return r.json()}).then(function(s){
    var el=document.getElementById('st');
    if(!s||!s.unix){el.textContent='暂无状态上报';return;}
    var ago=Math.max(0,Math.round(Date.now()/1000-s.unix));
    var t=ago<60?ago+'秒前':(ago<3600?Math.round(ago/60)+'分钟前':Math.round(ago/3600)+'小时前');
    var parts=[
      '最后上报'+t,
      '定位'+(s.fix?'已定位':'未定位'),
      'GNSS'+(s.gnss_on?'开':'关'),
      '缓存'+(s.cache!=null?s.cache:'-')+'条'
    ];
    if(s.bat!=null){ parts.push('电压'+Number(s.bat).toFixed(2)+'V'); }
    if(s.mem!=null&&s.mem>=0){
      parts.push('内存'+s.mem+'KB'+(s.free_mem!=null?'(余'+s.free_mem+'KB)':''));
    }
    if(s.drop!=null&&s.drop>0){ parts.push('丢弃'+s.drop+'条'); }
    if(s.ver){ parts.push('v'+s.ver); }
    if(s.rst){
      var rtxt='重启:'+s.rst;
      if(s.heal!=null&&s.heal>0){ rtxt+='(自愈'+s.heal+'次)'; }
      parts.push(rtxt);
    }else if(s.heal!=null&&s.heal>0){
      parts.push('自愈'+s.heal+'次');
    }
    el.textContent=parts.join(' · ');
    var warn=(s.drop>0)||(s.err)||(s.rst&&String(s.rst).indexOf('heal:')===0);
    el.style.color=warn?'#f1c40f':'#fff';
    var dl=document.getElementById('diagLink');
    if(dl){
      if(s.err){
        dl.style.background='#e74c3c'; dl.style.color='#fff'; dl.style.borderColor='#c0392b';
        dl.textContent='诊断日志(有异常)';
      }else if(s.rst&&String(s.rst).indexOf('heal:')===0){
        dl.style.background='#f39c12'; dl.style.color='#fff'; dl.style.borderColor='#d35400';
        dl.textContent='诊断日志(近期自愈)';
      }else{
        dl.style.background=''; dl.style.color=''; dl.style.borderColor='';
        dl.textContent='诊断日志';
      }
    }
  }).catch(function(){});
}
loadStatus();
setInterval(function(){ loadRecords(); loadStatus(); }, 30000);
</script>
</body>
</html>"""


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS records(
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            device  TEXT NOT NULL,
            ts      TEXT,
            unix    INTEGER,
            lat     REAL,
            lon     REAL,
            alt     REAL,
            speed   REAL,
            sats    INTEGER,
            rmc     TEXT,
            gga     TEXT,
            recv_at TEXT NOT NULL
        )
        """
    )
    # 时间范围查询索引(不存在时才建, 老库升级后自动补齐)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_records_unix ON records(unix)")
    conn.commit()
    return conn


@app.route("/", methods=["GET"])
@auth_required
def index():
    return Response(VIEW_HTML, mimetype="text/html")


def _record_diag_if_needed(data):
    """收到心跳中的异常日志(err)或新重启事件(boots/rst变化)时持久化到 DIAG_LOG_PATH。"""
    err_txt = data.get("err")
    has_err = isinstance(err_txt, str) and len(err_txt.strip()) > 0
    boots = data.get("boots")
    rst = data.get("rst")
    is_heal_rst = isinstance(rst, str) and rst.startswith("heal:")

    with DIAG_LOCK:
        kind = None
        if has_err:
            kind = "errdump"
        elif boots is not None and boots != LAST_DIAG_SEEN["boots"]:
            kind = "self_heal" if is_heal_rst else "boot"
        elif boots is None and is_heal_rst and rst != LAST_DIAG_SEEN["rst"]:
            kind = "self_heal"

        if boots is not None:
            LAST_DIAG_SEEN["boots"] = boots
        if rst is not None:
            LAST_DIAG_SEEN["rst"] = rst

        if not kind:
            return

        entry = {
            "recv_at": data.get("recv_at"),
            "kind": kind,
            "id": data.get("id"),
            "ver": data.get("ver"),
            "boots": boots,
            "heal": data.get("heal"),
            "rst": rst,
            "bat": data.get("bat"),
            "mem": data.get("mem"),
            "free_mem": data.get("free_mem"),
            "cache": data.get("cache"),
            "drop": data.get("drop"),
            "gnss_on": data.get("gnss_on"),
            "err": err_txt if has_err else None,
        }
        with open(DIAG_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            f.flush()


def _read_diag_entries(limit=50):
    if not os.path.exists(DIAG_LOG_PATH):
        return 0, []
    items = []
    with DIAG_LOCK:
        with open(DIAG_LOG_PATH, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                s = line.strip()
                if not s:
                    continue
                try:
                    items.append(json.loads(s))
                except Exception:
                    continue
    total = len(items)
    items.reverse()
    return total, items[:limit]


@app.route("/status", methods=["POST"])
def status_post():
    try:
        data = request.get_json(force=True)
    except Exception:
        return jsonify(code=400, msg="invalid json"), 400
    if not isinstance(data, dict):
        return jsonify(code=400, msg="bad payload"), 400
    tok = request.headers.get("X-Token") or data.get("token") or ""
    if TOKEN and tok != TOKEN:
        return jsonify(code=401, msg="bad token"), 401
    clean = dict(data)
    clean.pop("token", None)
    if "err" in clean:
        raw_err = clean.get("err")
        if isinstance(raw_err, str):
            cleaned_err = raw_err.replace("\x00", "").strip()
            if cleaned_err:
                clean["err"] = cleaned_err
            else:
                clean.pop("err", None)
        else:
            clean.pop("err", None)
    clean["recv_at"] = datetime.now(timezone.utc).isoformat()
    with STATUS_LOCK:
        # 整体替换最新心跳: 如果只 update, 上一条里有但本条不再上报的旧字段
        # (例如早期测试遗留下来的 bat) 会一直残留在内存状态里。
        LATEST_STATUS.clear()
        LATEST_STATUS.update(clean)
    _record_diag_if_needed(clean)
    return jsonify(code=0)


@app.route("/status", methods=["GET"])
@auth_required
def status_get():
    with STATUS_LOCK:
        return jsonify(dict(LATEST_STATUS))


@app.route("/diag", methods=["GET"])
@auth_required
def diag_get():
    """查看设备自愈重启与 errDump 异常诊断日志。默认 HTML，?format=json 返回 JSON。"""
    try:
        limit = int(request.args.get("limit", 50))
    except Exception:
        limit = 50
    limit = max(1, min(limit, 200))
    total, items = _read_diag_entries(limit)

    if request.args.get("format") == "json":
        return jsonify(code=0, total=total, items=items)

    def fmt_bj(iso_str):
        if not iso_str:
            return "-"
        try:
            dt = datetime.fromisoformat(str(iso_str))
            return dt.astimezone(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            return str(iso_str)

    rows_html = []
    for it in items:
        kind = str(it.get("kind") or "info")
        badge_color = "#e74c3c" if kind == "errdump" else ("#f39c12" if kind == "self_heal" else "#3498db")
        err_block = ""
        if it.get("err"):
            err_block = '<pre class="err">%s</pre>' % html.escape(str(it["err"]))
        rows_html.append(
            "<tr>"
            '<td class="num">%s</td>'
            '<td><span class="badge" style="background:%s">%s</span></td>'
            '<td class="num">%s</td>'
            '<td class="num">%s / %s</td>'
            '<td class="num">%s</td>'
            '<td class="num">%sV / %sKB</td>'
            "<td>%s</td>"
            "</tr>"
            % (
                html.escape(fmt_bj(it.get("recv_at"))),
                badge_color,
                html.escape(kind),
                html.escape(str(it.get("ver") or "-")),
                html.escape(str(it.get("boots") if it.get("boots") is not None else "-")),
                html.escape(str(it.get("heal") if it.get("heal") is not None else "-")),
                html.escape(str(it.get("rst") or "-")),
                html.escape(str(it.get("bat") if it.get("bat") is not None else "-")),
                html.escape(str(it.get("mem") if it.get("mem") is not None else "-")),
                err_block or "-",
            )
        )

    body = (
        '<!DOCTYPE html><html><head><meta charset="utf-8"><title>设备诊断与自愈日志</title>'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "<style>"
        "body{font-family:-apple-system,sans-serif;margin:0;background:#f7f9fa}"
        ".bar{background:#2c3e50;color:#fff;padding:10px 14px;font-size:15px}"
        ".bar a{margin-left:10px;padding:4px 10px;background:#fff;color:#2c3e50;border-radius:3px;text-decoration:none;font-size:13px}"
        "#wrap{padding:12px}table{border-collapse:collapse;width:100%%;background:#fff;font-size:13px}"
        "th,td{border:1px solid #ddd;padding:6px 8px;vertical-align:top}th{background:#eef2f5;text-align:left}"
        ".num{font-family:monospace;white-space:nowrap}"
        ".badge{color:#fff;padding:2px 6px;border-radius:3px;font-size:12px;font-family:monospace}"
        "pre.err{margin:0;white-space:pre-wrap;word-break:break-all;background:#fdf2f2;padding:6px;border:1px solid #f5c6cb;border-radius:3px;max-height:220px;overflow:auto}"
        "</style></head><body>"
        '<div class="bar">设备诊断与自愈日志（共 %d 条，显示最新 %d 条）'
        '<a href="/">返回地图</a><a href="/diag">刷新</a><a href="/diag?format=json">JSON</a></div>'
        '<div id="wrap"><table><thead><tr>'
        "<th>北京时间</th><th>类型</th><th>版本</th><th>启动/自愈</th><th>重启原因</th><th>电压/内存</th><th>异常日志 (errDump)</th>"
        "</tr></thead><tbody>%s</tbody></table></div></body></html>"
        % (total, len(items), "".join(rows_html) or '<tr><td colspan="7">暂无诊断记录</td></tr>')
    )
    return Response(body, mimetype="text/html; charset=utf-8")


@app.route("/static/<path:filename>")
def static_files(filename):
    return send_from_directory(STATIC_DIR, filename)


@app.route("/upload", methods=["POST"])
def upload():
    if request.content_length and request.content_length > MAX_BODY:
        return jsonify(code=413, msg="too large"), 413
    try:
        data = request.get_json(force=True)
    except Exception:
        return jsonify(code=400, msg="invalid json"), 400
    if not isinstance(data, dict):
        return jsonify(code=400, msg="bad payload"), 400

    tok = request.headers.get("X-Token") or data.get("token") or ""
    if TOKEN and tok != TOKEN:
        return jsonify(code=401, msg="bad token"), 401

    device = str(data.get("id", "unknown"))
    recs = data.get("recs")
    if not isinstance(recs, list):
        return jsonify(code=400, msg="recs must be list"), 400

    recv_at = datetime.now(timezone.utc).isoformat()

    def to_local_ts(v):
        """设备上报的 ts 是 UTC 字符串, 转成本地时间便于阅读.
        转换失败时原样返回, 绝不因格式化问题丢数据."""
        if not v:
            return v
        t = str(v).strip()
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
            try:
                dt = datetime.strptime(t[:19], fmt).replace(tzinfo=timezone.utc)
                return dt.astimezone().strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                continue
        return v

    conn = get_db()
    n = 0
    log_lines = []
    try:
        for r in recs:
            if not isinstance(r, dict):
                continue
            conn.execute(
                "INSERT INTO records(device, ts, unix, lat, lon, alt, speed, sats, rmc, gga, recv_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (device, to_local_ts(r.get("t")), r.get("unix"), r.get("lat"), r.get("lon"),
                 r.get("alt"), r.get("speed"), r.get("sats"), r.get("rmc"), r.get("gga"),
                 recv_at),
            )
            n += 1
            if r.get("rmc"):
                log_lines.append(str(r["rmc"]))
            if r.get("gga"):
                log_lines.append(str(r["gga"]))
            log_lines.append("")
        conn.commit()
    finally:
        conn.close()

    if log_lines:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write("\n".join(log_lines) + "\n")
            f.flush()

    return jsonify(code=0, n=n)


@app.route("/records", methods=["GET"])
@auth_required
def records():
    """分页返回记录, 最新在前.
    参数: page(1 起), size(每页条数 20/50/100, 上限 1000); 兼容旧的 n=N 写法."""
    if request.args.get("n") is not None:
        try:
            size = int(request.args.get("n", 20))
        except Exception:
            size = 20
        page = 1
    else:
        try:
            page = int(request.args.get("page", 1))
        except Exception:
            page = 1
        try:
            size = int(request.args.get("size", 20))
        except Exception:
            size = 20
    page = max(1, page)
    size = max(1, min(size, 1000))
    offset = (page - 1) * size

    conn = get_db()
    try:
        total = conn.execute("SELECT COUNT(*) FROM records").fetchone()[0]
        rng = conn.execute(
            "SELECT MIN(unix), MAX(unix) FROM records WHERE unix IS NOT NULL"
        ).fetchone()
        rows = conn.execute(
            "SELECT id, device, ts, unix, lat, lon, alt, speed, sats "
            "FROM records ORDER BY id DESC LIMIT ? OFFSET ?",
            (size, offset)).fetchall()
    finally:
        conn.close()
    cols = ["id", "device", "ts", "unix", "lat", "lon", "alt", "speed", "sats"]
    return jsonify(
        records=[dict(zip(cols, r)) for r in rows],
        total=total, page=page, size=size,
        min_unix=rng[0], max_unix=rng[1],
    )


@app.route("/meta", methods=["GET"])
@auth_required
def meta():
    """返回记录总数、时间轴范围、以及"有定位点"的序号轴范围.
    前端滑条横轴用序号(npts), 时间只用于显示标签."""
    conn = get_db()
    try:
        total = conn.execute("SELECT COUNT(*) FROM records").fetchone()[0]
        rng = conn.execute(
            "SELECT MIN(unix), MAX(unix) FROM records WHERE unix IS NOT NULL"
        ).fetchone()
        npts = conn.execute(
            "SELECT COUNT(*) FROM records "
            "WHERE lat IS NOT NULL AND lon IS NOT NULL").fetchone()[0]
        prng = conn.execute(
            "SELECT MIN(unix), MAX(unix) FROM records "
            "WHERE lat IS NOT NULL AND lon IS NOT NULL AND unix IS NOT NULL"
        ).fetchone()
    finally:
        conn.close()
    return jsonify(code=0, total=total, min_unix=rng[0], max_unix=rng[1],
                   npts=npts,
                   pmin_unix=prng[0], pmax_unix=prng[1])


@app.route("/track", methods=["GET"])
@auth_required
def track():
    """返回轨迹点(按时间正序), 用于地图打点连线.
    两种选择方式:
      1) i0/i1  —— 按"有定位记录的序号"(0 基, 含两端). 前端横轴用序号, 停车/停机
                   造成的空白不会占掉滑条, 这是默认方式.
      2) from/to —— 按 unix 秒范围, 兼容旧调用.
    返回点上限 5000, 超出时按固定步长抽稀."""
    def _int(name, dflt=0):
        try:
            return int(request.args.get(name, dflt))
        except Exception:
            return dflt

    conn = get_db()
    try:
        if request.args.get("i0") is not None or request.args.get("i1") is not None:
            # 按序号: 先取总点数, 再按 LIMIT/OFFSET 切一段
            ttl = conn.execute(
                "SELECT COUNT(*) FROM records "
                "WHERE lat IS NOT NULL AND lon IS NOT NULL").fetchone()[0]
            i0 = max(0, _int("i0", 0))
            i1 = _int("i1", ttl - 1)
            if i1 < 0 or i1 > ttl - 1:
                i1 = ttl - 1
            if i0 > i1:
                i0, i1 = i1, i0
            n = i1 - i0 + 1
            rows = []
            if n > 0:
                rows = conn.execute(
                    "SELECT id, unix, lat, lon, speed "
                    "FROM records "
                    "WHERE lat IS NOT NULL AND lon IS NOT NULL "
                    "ORDER BY unix ASC, id ASC "
                    "LIMIT ? OFFSET ?",
                    (n, i0)).fetchall()
        else:
            t_from = _int("from")
            t_to = _int("to")
            if t_to <= 0:
                t_to = 2 ** 31
            if t_from > t_to:
                t_from, t_to = t_to, t_from
            rows = conn.execute(
                "SELECT id, unix, lat, lon, speed "
                "FROM records "
                "WHERE unix BETWEEN ? AND ? AND lat IS NOT NULL AND lon IS NOT NULL "
                "ORDER BY unix ASC",
                (t_from, t_to)).fetchall()
    finally:
        conn.close()

    MAXPTS = 5000
    step = 1
    if len(rows) > MAXPTS:
        step = int((len(rows) + MAXPTS - 1) / MAXPTS)
        # 抽稀但保证保留最后一个点
        picked = [rows[i] for i in range(0, len(rows), step)]
        if picked and picked[-1] is not rows[-1]:
            picked.append(rows[-1])
    else:
        picked = rows

    cols = ["id", "unix", "lat", "lon", "speed"]
    return jsonify(code=0, n=len(picked), raw=len(rows), step=step,
                   points=[dict(zip(cols, r)) for r in picked])


@app.route("/axmap", methods=["GET"])
@auth_required
def axmap():
    """返回整条"序号轴"每一格的 unix 时刻数组, 供前端滑条把序号换成显示时间.
    只是 630 个整数, 约几 KB; 记录涨到几万条时前端改用按时段查询即可."""
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT unix FROM records "
            "WHERE lat IS NOT NULL AND lon IS NOT NULL "
            "ORDER BY unix ASC, id ASC").fetchall()
    finally:
        conn.close()
    return jsonify(code=0, n=len(rows), times=[r[0] for r in rows])


@app.route("/export", methods=["GET"])
@auth_required
def export():
    if not os.path.exists(LOG_PATH):
        return Response("", mimetype="text/plain")
    with open(LOG_PATH, "rb") as f:
        return Response(f.read(), mimetype="text/plain")


def _fetch_all(only_fix=False):
    sql = "SELECT id, ts, unix, lat, lon, alt, speed, sats FROM records"
    if only_fix:
        sql += " WHERE lat IS NOT NULL AND lon IS NOT NULL"
    sql += " ORDER BY unix ASC, id ASC"
    conn = get_db()
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def _fmt_utc(u):
    return datetime.fromtimestamp(u, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@app.route("/download.csv", methods=["GET"])
@auth_required
def download_csv():
    """全量导出 CSV。Excel 直接可开; 加 BOM 防止中文/编码乱码。"""
    rows = _fetch_all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "utc_time", "unix", "beijing_time",
                "lat", "lon", "alt_m", "speed_kn", "sats"])
    for r in rows:
        bj = datetime.fromtimestamp(r[2], timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M:%S")
        w.writerow([r[0], _fmt_utc(r[2]), r[2], bj,
                    "" if r[3] is None else r[3],
                    "" if r[4] is None else r[4],
                    "" if r[5] is None else r[5],
                    "" if r[6] is None else r[6],
                    "" if r[7] is None else r[7]])
    data = "\ufeff" + buf.getvalue()
    name = "gps_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".csv"
    return Response(data, mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="%s"' % name})


def _seg_dist_m(p, a, b):
    """点 p 到线段 ab 的近似距离(米)。经纬度按等距圆柱投影本地展开。"""
    lat0 = math.radians((a[0] + b[0]) / 2.0)
    kx = math.cos(lat0) * 111320.0
    ky = 110540.0
    px, py = p[1] * kx, p[0] * ky
    ax, ay = a[1] * kx, a[0] * ky
    bx, by = b[1] * kx, b[0] * ky
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _simplify(pts, tol_m):
    """道格拉斯-普克抽稀。pts 为 [(lat, lon, ...)]。返回保留的点。"""
    n = len(pts)
    if n <= 2 or tol_m <= 0:
        return list(pts)
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        best, idx = -1.0, -1
        for k in range(i + 1, j):
            d = _seg_dist_m(pts[k], pts[i], pts[j])
            if d > best:
                best, idx = d, k
        if idx > 0 and best > tol_m:
            keep[idx] = True
            stack.append((i, idx))
            stack.append((idx, j))
    return [p for p, k in zip(pts, keep) if k]


def _smooth(pts, passes=3):
    """移动平均平滑, 首尾点固定。pts 为 [(lat, lon, alt)]。"""
    if len(pts) < 3 or passes <= 0:
        return list(pts)
    cur = [list(p) for p in pts]
    n = len(cur)
    for _ in range(passes):
        nxt = [list(p) for p in cur]
        for i in range(1, n - 1):
            for d in range(3):
                nxt[i][d] = (cur[i - 1][d] + 2.0 * cur[i][d] + cur[i + 1][d]) / 4.0
        cur = nxt
    return [tuple(p) for p in cur]


def _track_points(only_fix=True):
    """取出 (lat, lon, alt) 三元组, 过滤空定位与明显漂移。"""
    rows = [r for r in _fetch_all(only_fix=only_fix) if r[3] is not None and r[4] is not None]
    return [(float(r[3]), float(r[4]), float(r[5]) if r[5] is not None else 0.0) for r in rows]


def _prepare_track(tol, smooth_passes):
    """抽稀 + 平滑。tol 单位米, 0 表示不抽稀。"""
    pts = _track_points()
    orig = len(pts)
    if tol and tol > 0:
        pts = _simplify(pts, tol)
    if smooth_passes and smooth_passes > 0:
        pts = _smooth(pts, smooth_passes)
    return pts, orig


def _track_series():
    """带时间戳的轨迹点 [(lat, lon, alt, unix)]。"""
    rows = [r for r in _fetch_all(only_fix=True) if r[3] is not None and r[4] is not None]
    return [(float(r[3]), float(r[4]), float(r[5]) if r[5] is not None else 0.0, int(r[2]))
            for r in rows]


def _dist_m(a, b):
    kx = math.cos(math.radians((a[0] + b[0]) / 2.0)) * 111320.0
    return math.hypot((b[1] - a[1]) * kx, (b[0] - a[0]) * 110540.0)


def _dedupe_stationary(series, radius_m=30.0, min_gap_s=180):
    """把原地漂移的点收拢成一个点。
    判定: 与上一个保留点距离 < radius_m 且时间间隔 >= min_gap_s。
    保留该簇的第一个点(位置更接近真实停车点), 后续漂移点丢弃。
    """
    if len(series) < 2:
        return list(series)
    out = [series[0]]
    for p in series[1:]:
        last = out[-1]
        if _dist_m(last, p) < radius_m and (p[3] - last[3]) >= min_gap_s:
            # 原地漂移: 不新增点, 但把时间戳顺延, 保证线的时间属性连续
            out[-1] = (last[0], last[1], last[2], p[3])
        else:
            out.append(p)
    return out


def _densify(series, step_m=50.0, max_gap_m=3000.0, max_points=20000):
    """把稀疏段按线性插值加密, 让 Google Earth 里的折线看起来圆滑。
    只对 <= max_gap_m 的段插值; 更大的跳跃(断网/休眠)保持原样, 避免画出假的直线。
    """
    if len(series) < 2:
        return [(p[0], p[1], p[2]) for p in series]
    out = []
    total = 0
    for i in range(len(series) - 1):
        a, b = series[i], series[i + 1]
        out.append((a[0], a[1], a[2]))
        d = _dist_m(a, b)
        if d <= step_m or d > max_gap_m:
            continue
        n = int(d / step_m)
        if total + n > max_points:
            continue
        for k in range(1, n):
            t = k / float(n)
            out.append((a[0] + (b[0] - a[0]) * t,
                        a[1] + (b[1] - a[1]) * t,
                        a[2] + (b[2] - a[2]) * t))
        total += n
    out.append((series[-1][0], series[-1][1], series[-1][2]))
    return out


def _build_curve(tol=0.0, smooth_passes=4, densify_m=60.0, max_gap_m=3000.0):
    """完整处理链: 收拢漂移 -> 抽稀 -> 加密 -> 平滑。
    返回 (点列表[(lat,lon,alt)], 原始点数)
    """
    series = _track_series()
    orig = len(series)
    series = _dedupe_stationary(series)
    dedup = len(series)
    if tol and tol > 0:
        kept = _simplify([(p[0], p[1], p[2]) for p in series], tol)
        # 把时间戳按位置回填(简化不改变顺序, 用最近邻匹配)
        idx = 0
        restored = []
        for p in kept:
            best, bi = 1e18, idx
            for j in range(idx, len(series)):
                dd = _dist_m((p[0], p[1]), (series[j][0], series[j][1]))
                if dd < best:
                    best, bi = dd, j
                elif best < 1.0:
                    break
            restored.append(series[bi])
            idx = bi
        series = restored
    dense = _densify(series, step_m=densify_m, max_gap_m=max_gap_m)
    if smooth_passes and smooth_passes > 0:
        dense = _smooth(dense, smooth_passes)
    return dense, orig


@app.route("/download.gpx", methods=["GET"])
@auth_required
def download_gpx():
    """GPX 1.1 轨迹导出。
    默认输出一条收拢漂移+加密+平滑后的曲线, 不含航点。?pts=1 才附带航点。
    参数: smooth=平滑次数(默认4,0=关) tol=抽稀容差米(默认0) dense=加密步长米(默认60)
    """
    tol = float(request.args.get("tol", 0))
    sm = int(request.args.get("smooth", 4))
    dense = float(request.args.get("dense", 60))
    want_pts = request.args.get("pts", "0") in ("1", "true", "yes")
    pts, orig = _build_curve(tol, sm, densify_m=dense)
    now = _fmt_utc(int(time.time()))
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<gpx version="1.1" creator="gps-receiver"',
           '     xmlns="http://www.topografix.com/GPX/1/1">',
           '  <metadata><name>GPS 轨迹</name><time>%s</time>' % now,
           '    <desc>原始 %d 点, 曲线 %d 点 (加密 %.0fm, 平滑 %d 次)</desc>' % (
               orig, len(pts), dense, sm),
           '  </metadata>']
    if want_pts:
        for i, p in enumerate(pts):
            out.append('  <wpt lat="%.7f" lon="%.7f"><ele>%.1f</ele><name>%d</name></wpt>' % (
                p[0], p[1], p[2], i + 1))
    out.append('  <trk><name>GPS 轨迹</name><trkseg>')
    for p in pts:
        out.append('    <trkpt lat="%.7f" lon="%.7f"><ele>%.1f</ele></trkpt>' % (p[0], p[1], p[2]))
    out.append('  </trkseg></trk>')
    out.append('</gpx>')
    name = "gps_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".gpx"
    return Response("\n".join(out), mimetype="application/gpx+xml; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="%s"' % name})


@app.route("/download.kml", methods=["GET"])
@auth_required
def download_kml():
    """KML 轨迹导出。
    默认**只画一条平滑曲线**, 不输出任何点 Placemark —— 满屏小方块就是点标记造成的。
    曲线做了三件事: 收拢原地漂移 -> 稀疏段加密 -> 移动平均平滑。
    要回看原始打点用 ?pts=1。
    参数:
      smooth=平滑次数 (默认 4, 0=关)
      dense =加密步长米 (默认 60, 0=不加密)
      tol   =抽稀容差米 (默认 0=不抽稀)
      gap   =超过此距离(米)的跳跃不加密 (默认 3000, 防止断网站画出假直线)
      pts   =1 时额外输出点标记
    """
    tol = float(request.args.get("tol", 0))
    sm = int(request.args.get("smooth", 4))
    dense = float(request.args.get("dense", 60))
    gap = float(request.args.get("gap", 3000))
    want_pts = request.args.get("pts", "0") in ("1", "true", "yes")
    pts, orig = _build_curve(tol, sm, densify_m=dense, max_gap_m=gap)
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<kml xmlns="http://www.opengis.net/kml/2.2">',
           '<Document>',
           '  <name>GPS 轨迹</name>',
           '  <description>原始 %d 点, 曲线 %d 点 (加密 %.0fm, 平滑 %d 次)</description>' % (
               orig, len(pts), dense, sm),
           '  <Style id="trk">',
           '    <LineStyle><color>ffe53935</color><width>4</width></LineStyle>',
           '  </Style>',
           '  <Placemark>',
           '    <name>轨迹路线</name>',
           '    <styleUrl>#trk</styleUrl>',
           '    <LineString>',
           '      <tessellate>1</tessellate>',
           '      <altitudeMode>clampToGround</altitudeMode>',
           '      <coordinates>']
    out.append(" ".join("%.7f,%.7f,%.1f" % (p[1], p[0], p[2]) for p in pts))
    out.append('      </coordinates>')
    out.append('    </LineString>')
    out.append('  </Placemark>')
    if want_pts:
        out.append('  <Folder><name>上报点</name>')
        for i, p in enumerate(pts):
            out.append('    <Placemark><name>%d</name>'
                       '<Point><coordinates>%.7f,%.7f,%.1f</coordinates></Point></Placemark>' % (
                           i + 1, p[1], p[0], p[2]))
        out.append('  </Folder>')
    out.append('</Document>')
    out.append('</kml>')
    name = "gps_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".kml"
    return Response("\n".join(out), mimetype="application/vnd.google-earth.kml+xml; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="%s"' % name})


if __name__ == "__main__":
    host = os.environ.get("GPS_HOST", "127.0.0.1")
    port = int(os.environ.get("GPS_PORT", "8089"))
    app.run(host=host, port=port, threaded=True)
