"""Static accessibility, interaction-state and new-copy regression checks for the web UI."""

import json
import re
import shutil
import subprocess
from html.parser import HTMLParser

import pytest
from src.config import ROOT

WEB = ROOT / "dashboard/web"
PAGES = ("index", "attacks", "transfer", "research")


class _AccessibilityParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids: list[str] = []
        self.skip_links: list[dict[str, str]] = []
        self.main_attrs: dict[str, str] = {}
        self.buttons: list[dict[str, str]] = []
        self.controls: list[tuple[str, dict[str, str], bool]] = []
        self.label_targets: set[str] = set()
        self.label_depth = 0
        self.inline_handlers: list[tuple[str, str]] = []
        self.scripts: list[dict[str, str]] = []
        self.stylesheets: list[str] = []
        self.illustrations: list[dict[str, str]] = []

    def handle_starttag(self, tag, attrs):
        values = {key: value or "" for key, value in attrs}
        if "id" in values:
            self.ids.append(values["id"])
        if tag == "label":
            self.label_depth += 1
            if "for" in values:
                self.label_targets.add(values["for"])
        if tag == "a" and values.get("class") == "skip-link":
            self.skip_links.append(values)
        if tag == "main":
            self.main_attrs = values
        if tag == "button":
            self.buttons.append(values)
        if tag in {"input", "select", "textarea"}:
            self.controls.append((tag, values, self.label_depth > 0))
        if tag == "img":
            self.illustrations.append(values)
        if tag == "script" and values.get("src"):
            self.scripts.append(values)
        if tag == "link" and values.get("rel") == "stylesheet":
            self.stylesheets.append(values.get("href", ""))
        for name in values:
            if name == "style" or name.startswith("on"):
                self.inline_handlers.append((tag, name))

    def handle_endtag(self, tag):
        if tag == "label" and self.label_depth:
            self.label_depth -= 1


@pytest.mark.parametrize("page", PAGES)
def test_pages_expose_accessible_structure_and_controls(page):
    parser = _AccessibilityParser()
    html = (WEB / f"{page}.html").read_text()
    parser.feed(html)
    assert parser.skip_links == [{"class": "skip-link", "href": "#main-content"}]
    assert parser.main_attrs.get("id") == "main-content"
    assert parser.main_attrs.get("tabindex") == "-1"
    assert len(parser.ids) == len(set(parser.ids)), "duplicate ids"
    assert parser.buttons and all(button.get("type") == "button" for button in parser.buttons)
    assert not parser.inline_handlers
    for tag, attrs, wrapped in parser.controls:
        if attrs.get("type") == "hidden":
            continue
        labelled = (
            wrapped
            or bool(attrs.get("aria-label"))
            or (attrs.get("id", "") in parser.label_targets)
        )
        assert labelled, f"{page}: unlabeled {tag} {attrs.get('id')}"
    decorative = [
        image for image in parser.illustrations if "official-logo" not in image.get("class", "")
    ]
    assert decorative and all(
        image.get("aria-hidden") == "true" and image.get("alt") == "" for image in decorative
    )
    assert all(not source["src"].startswith(("http:", "https:", "//")) for source in parser.scripts)
    assert all(not href.startswith(("http:", "https:", "//")) for href in parser.stylesheets)
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>", html), "inline script on page"
    assert not re.search(r"<style\b", html), "inline style block on page"


def test_shared_interaction_styles_cover_responsive_and_assistive_states():
    styles = (WEB / "styles.css").read_text()
    theme = (WEB / "theme.css").read_text()
    assert 'aside nav :is(a[aria-current="page"], button.active):hover' in styles
    assert ":focus-visible" in styles
    assert "min-height: 2.5rem" in styles
    assert "@media (max-width: 760px)" in styles
    assert "forced-colors: active" in theme
    assert "prefers-reduced-motion: reduce" in theme
    assert "@media print" in theme
    assert "prefers-color-scheme" not in theme
    assert ".illustration { display: none" in (WEB / "visuals.css").read_text()
    assert 'class="page-toc"' in (WEB / "index.html").read_text()


@pytest.mark.skipif(shutil.which("node") is None, reason="Optional Node runtime unavailable")
def test_new_ui_copy_is_formal_arabic_and_round_trips():
    script = r"""
const assert=require('node:assert/strict');
const {translate}=require(process.argv[1]);
const updated=[
  'Research project','On this page','evaluated rows','L2 · CW optimization',
  'Loading batch history…','Preparing CSV export…','History CSV export is ready.',
  'Recorded MNIST figure unavailable.'
];
for(const text of updated){
  const ar=translate(text,'ar');
  assert.match(ar,/[\u0600-\u06ff]/,text);
  assert.equal(translate(ar,'en'),text,text);
  assert.ok(!/مفيش|علشان|الموديل|إزاي|التيم/.test(ar),ar);
}
assert.equal(translate('ASR','ar'),'ASR');
assert.equal(translate('Epsilon','ar'),'ε');
"""
    result = subprocess.run(
        [shutil.which("node"), "-e", script, str(WEB / "locale.js")],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(shutil.which("node") is None, reason="Optional Node runtime unavailable")
def test_transfer_loading_state_sets_and_clears_busy_and_safe_fetch_options():
    script = r"""
const assert=require('node:assert/strict');
const fs=require('fs');
const data=JSON.parse(fs.readFileSync(0,'utf8'));
(async()=>{
  const attributes={}, elements={}, requests=[];
  const element=id=>elements[id] ||= {
    value:'0',innerHTML:'',textContent:'',disabled:false,children:[],
    setAttribute(name,value){attributes[id+':'+name]=value;},
    replaceChildren(...nodes){this.children=nodes; this.innerHTML='';}
  };
  global.document={
    documentElement:{lang:'en'},addEventListener:()=>{},
    getElementById:element,
    createElement:tag=>({tag,value:'',textContent:'',type:'',id:'',onclick:null}),
    createTextNode:text=>({textContent:text})
  };
  let resolveAttacks;
  global.fetch=(url,options)=>{
    requests.push({url,options});
    if(url.includes('attacks')) return new Promise(resolve=>{resolveAttacks=resolve;});
    return Promise.resolve({ok:true,json:async()=>data.context});
  };
  delete require.cache[require.resolve('./dashboard/web/transfer.js')];
  require('./dashboard/web/transfer.js');
  await new Promise(setImmediate);
  assert.equal(element('transfer-refresh').disabled,true);
  assert.equal(attributes['transfer-refresh:aria-busy'],'true');
  assert.equal(attributes['transfer-content:aria-busy'],'true');
  assert.equal(requests.length,2);
  for(const request of requests){
    assert.equal(request.options.credentials,'omit');
    assert.equal(request.options.redirect,'error');
    assert.ok(request.options.signal);
  }
  resolveAttacks({ok:true,json:async()=>({experiments:[]})});
  await new Promise(setImmediate);
  await new Promise(setImmediate);
  assert.equal(element('transfer-refresh').disabled,false);
  assert.equal(attributes['transfer-refresh:aria-busy'],'false');
  assert.equal(attributes['transfer-content:aria-busy'],'false');
  assert.ok(element('transfer-content').innerHTML.includes('No measured results'));
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
    context = {
        "mappings": [],
        "references": [],
    }
    result = subprocess.run(
        [shutil.which("node"), "-e", script, str(WEB / "transfer.js")],
        input=json.dumps({"context": context}),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_scripts_have_no_untyped_buttons():
    for path in WEB.glob("*.js"):
        for match in re.finditer(r"<button\b[^>]*>", path.read_text()):
            assert 'type="button"' in match.group(0), (path.name, match.group(0))


@pytest.mark.skipif(shutil.which("node") is None, reason="Optional Node runtime unavailable")
def test_attack_reset_state_tracks_filters_and_loading_sets_busy():
    script = r"""
const assert=require('node:assert/strict');
const elements={}, attrs={};
function makeElement(id, value){
  return elements[id] ||= {
    value: value || '', innerHTML:'', textContent:'', disabled:false, children:[],
    setAttribute(name,value){attrs[id+':'+name]=value;},
    replaceChildren(...nodes){this.children=nodes; this.innerHTML='';}
  };
}
const refresh=makeElement('attack-refresh');
const stateNode=makeElement('attack-state');
const content=makeElement('attack-content');
const experiment=makeElement('attack-experiment','0');
const norm=makeElement('attack-norm','Linf');
const method=makeElement('attack-method','all');
const reset=makeElement('attack-reset');
global.document={
  getElementById:id=>elements[id] || makeElement(id),
  createElement:tag=>({tag,value:'',textContent:'',type:'',id:'',onclick:null}),
  createTextNode:text=>({textContent:text})
};
const metrics={samples:10,clean_correct:8,attacked_correct:5,asr_denominator:8,
  clean_accuracy:.8,attacked_accuracy:.5,successful_attacks:3,attack_success_rate:.375,
  mean_norms:{L0:2,L2:.3,Linf:.2}};
const row={attack:'FGSM',norm:'Linf',parameters:{epsilon:.1,random_start:false},metrics,
  library:'ART',library_version:'1.20.1',projection:'each_step',
  cross_check:{status:'not_run',reason:'fixture'}};
const cw={...row,attack:'CW-L2',norm:'L2',parameters:{iterations:100,confidence:0},projection:'after_generation'};
const report={identity:{dataset:'ember2018',model_version:'baseline_v1',split:'test',samples:10,
  model_sha256:'a'.repeat(64),indices_sha256:'b'.repeat(64),constraint_sha256:'c'.repeat(64),seed:42,threshold:.5},
  constraint:{status:'reviewed_feature_space',reviewer:'fixture'},results:[row,cw],
  generated_at:'2026-11-14',compatibility_id:'abcdef1234567890'};
let resolveFetch; const requests=[];
global.fetch=(url,options)=>{
  requests.push({url,options});
  return new Promise(resolve=>{resolveFetch=resolve;});
};
delete require.cache[require.resolve('./dashboard/web/attacks.js')];
require('./dashboard/web/attacks.js');
(async()=>{
  assert.equal(refresh.disabled,true);
  assert.equal(attrs['attack-refresh:aria-busy'],'true');
  assert.equal(attrs['attack-content:aria-busy'],'true');
  assert.equal(stateNode.textContent,'Loading completed experiments…');
  assert.equal(requests.length,1);
  assert.equal(requests[0].options.credentials,'omit');
  assert.equal(requests[0].options.redirect,'error');
  assert.ok(requests[0].options.signal);
  resolveFetch({ok:true,json:async()=>({experiments:[report],unavailable_reports:0})});
  await new Promise(setImmediate); await new Promise(setImmediate);
  assert.equal(refresh.disabled,false);
  assert.equal(attrs['attack-refresh:aria-busy'],'false');
  assert.equal(attrs['attack-content:aria-busy'],'false');
  assert.match(stateNode.textContent,/Completed experiment snapshots: 1/);
  assert.ok(content.innerHTML.includes('50.00%'));
  assert.equal(reset.disabled,true);
  norm.value='L2'; norm.onchange();
  assert.equal(reset.disabled,false);
  assert.ok(content.innerHTML.includes('CW-L2 optimization'));
  reset.onclick();
  assert.equal(experiment.value,'0');
  assert.equal(norm.value,'Linf');
  assert.equal(method.value,'all');
  assert.equal(reset.disabled,true);
  assert.ok(content.innerHTML.includes('Accuracy change versus epsilon'));
  assert.ok(content.innerHTML.includes('aria-pressed="true">Accuracy change (pp)'));
  assert.ok(!content.innerHTML.includes('Accuracy (0–100%)'));
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
    result = subprocess.run(
        [shutil.which("node"), "-e", script, str(WEB / "attacks.js")],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(shutil.which("node") is None, reason="Optional Node runtime unavailable")
def test_prediction_loading_and_gate_states_set_busy_and_keep_submit_disabled():
    script = r"""
const assert=require('node:assert/strict');
const elements={}, attrs={};
function makeElement(id, disabled){
  return elements[id] ||= {
    value:'', disabled:!!disabled, textContent:'', attributes:{},
    setAttribute(name,value){attrs[id+':'+name]=value; this.attributes[name]=value;},
    replaceChildren(){this.innerHTML='';},
    toggleAttribute(name,force){
      if(force){attrs[id+':'+name]=''; this.attributes[name]='';}
      else {delete attrs[id+':'+name]; delete this.attributes[name];}
    }
  };
}
makeElement('prediction-submit', true);
makeElement('baseline-load'); makeElement('baseline-info'); makeElement('prediction-token');
makeElement('prediction-rows'); makeElement('prediction-representation');
makeElement('prediction-file'); makeElement('prediction-result');
makeElement('history-load'); makeElement('history-export'); makeElement('history-result');
global.document={getElementById:id=>elements[id] || makeElement(id)};
let resolveFetch; const requests=[];
global.fetch=(url,options)=>{
  requests.push({url,options});
  return new Promise(resolve=>{resolveFetch=resolve;});
};
require('./dashboard/web/prediction.js');
(async()=>{
  const baseline=elements['baseline-load'], info=elements['baseline-info'];
  const tokenInput=elements['prediction-token'], clearBtn=elements['prediction-file-clear'];
  const fileInput=elements['prediction-file'];
  assert.equal(typeof baseline.onclick,'function');
  assert.equal(typeof clearBtn.onclick,'function');
  assert.equal(clearBtn.disabled,true);
  await baseline.onclick();
  assert.equal(requests.length,0);
  assert.equal(info.textContent,'Enter a prediction access token first.');
  assert.equal(elements['prediction-submit'].disabled,true);
  tokenInput.value='synthetic-test-token';
  baseline.onclick();
  assert.equal(baseline.disabled,true);
  assert.equal(elements['prediction-submit'].disabled,true);
  assert.equal(attrs['baseline-load:aria-busy'],'true');
  assert.equal(info.textContent,'Loading frozen model identity…');
  assert.ok('data-ui-copy' in info.attributes);
  assert.equal(requests[0].url,'/v1/baseline');
  assert.equal(requests[0].options.credentials,'omit');
  assert.equal(requests[0].options.redirect,'error');
  assert.equal(requests[0].options.cache,'no-store');
  assert.ok(requests[0].options.signal);
  resolveFetch({ok:false,status:503});
  await new Promise(setImmediate); await new Promise(setImmediate);
  assert.equal(info.textContent,'Prediction unavailable: token not configured or M1 baseline not frozen.');
  assert.equal(baseline.disabled,false);
  assert.equal(attrs['baseline-load:aria-busy'],'false');
  assert.equal(elements['prediction-submit'].disabled,true);
  baseline.onclick();
  resolveFetch({ok:true,json:async()=>({model_version:'fixture',preprocessing_sha256:'a',feature_schema_sha256:'b'})});
  await new Promise(setImmediate); await new Promise(setImmediate);
  assert.equal(elements['prediction-submit'].disabled,false);
  tokenInput.value='changed-token'; tokenInput.oninput();
  assert.equal(elements['prediction-submit'].disabled,true);
  assert.equal(info.textContent,'No frozen model loaded.');
  fileInput.files=[{name:'rows.json',size:10}]; fileInput.onchange();
  assert.equal(clearBtn.disabled,false);
  clearBtn.onclick();
  assert.equal(fileInput.value,'');
  assert.equal(clearBtn.disabled,true);
  const hload=elements['history-load'], hexport=elements['history-export'], hresult=elements['history-result'];
  hload.onclick();
  assert.equal(hload.disabled,true);
  assert.equal(hexport.disabled,true);
  assert.equal(attrs['history-load:aria-busy'],'true');
  assert.equal(hresult.textContent,'Loading batch history…');
  resolveFetch({ok:true,json:async()=>({items:[]})});
  await new Promise(setImmediate); await new Promise(setImmediate);
  assert.equal(hload.disabled,false);
  assert.equal(hexport.disabled,false);
  assert.equal(attrs['history-load:aria-busy'],'false');
  assert.ok(hresult.textContent.includes('"items": []'));
  assert.ok(!('data-ui-copy' in hresult.attributes));
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
    result = subprocess.run(
        [shutil.which("node"), "-e", script, str(WEB / "prediction.js")],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_print_styles_keep_wide_tables_within_the_page():
    theme = (WEB / "theme.css").read_text()
    print_rules = theme.split("@media print", 1)[1]
    assert "table { white-space: normal;" in print_rules
    assert "overflow-wrap: anywhere;" in print_rules
    assert "min-width: 0;" in print_rules
    assert "break-inside: auto;" in print_rules
