<template>
  <div class="workspace">
    <div class="heading"><div><h2>反应条件工作台</h2><p>寻找历史案例，对照实验条件，核对依据并保存比较。</p></div><a-button :loading="importing" @click="importPilot">接入公开示例数据</a-button></div>
    <a-alert type="info" show-icon message="历史案例不代表最优条件。未审核记录、测量口径和不可比原因会明确展示。" />
    <a-tabs v-model:activeKey="tab">
      <a-tab-pane key="cases" tab="检索与比较">
        <a-card size="small"><a-space wrap>
          <a-input v-model:value="query.q" placeholder="名称、试剂、来源关键词" style="width:210px" @pressEnter="search(true)" />
          <a-input v-model:value="query.smiles" placeholder="底物 SMILES（可选）" style="width:220px" />
          <a-select v-model:value="query.family" allow-clear placeholder="反应家族" style="width:150px" :options="families" />
          <a-input-number v-model:value="query.temperature_max" placeholder="最高温度 °C" />
          <a-input-number v-model:value="query.time_max" placeholder="最长时间 h" />
          <a-input-number v-model:value="query.yield_min" :min="0" :max="100" placeholder="最低收率 %" />
          <a-select v-model:value="query.review_status" allow-clear placeholder="审核状态" style="width:120px" :options="statuses" />
          <a-button type="primary" :loading="loading" @click="search(true)">检索案例</a-button>
        </a-space></a-card>
        <div class="toolbar"><span>共 {{ total }} 条 · 已选 {{ selected.length }} 条</span><a-space>
          <a-button :disabled="selected.length<2" :loading="comparing" @click="compare">比较所选案例</a-button>
          <a-button v-if="comparison" type="primary" :loading="saving" @click="save">保存比较</a-button>
          <a-button @click="selected=[]">清空选择</a-button></a-space></div>
        <a-table :columns="columns" :data-source="items" row-key="id" size="small" :loading="loading" :scroll="{x:1000}"
          :row-selection="{selectedRowKeys:selected,onChange:selectRows,preserveSelectedRowKeys:true}"
          :pagination="{current:page,pageSize:20,total,onChange:changePage}">
          <template #bodyCell="{column,record}">
            <a v-if="column.key==='name'" @click="openObject(record.id)">{{ record.display_name }}</a>
            <span v-else-if="column.key==='temperature'">{{ temperature(record) }}</span>
            <span v-else-if="column.key==='time'">{{ record.time_hours ?? '未报告' }}</span>
            <span v-else-if="column.key==='yield'">{{ record.yield_value ?? '未明确' }}<span v-if="record.yield_value!=null">%</span><br/><small>{{ record.yield_kind }}</small></span>
            <a-tag v-else-if="column.key==='review'" :color="record.review_status==='approved'?'green':'orange'">{{ statusText(record.review_status) }}</a-tag>
            <span v-else-if="column.key==='similarity'">{{ record.similarity==null?'—':record.similarity.toFixed(3) }}</span>
          </template>
          <template #emptyText><a-empty description="暂无匹配案例。请调整条件或接入公开示例数据。" /></template>
        </a-table>
        <a-card v-if="comparison" title="条件比较" class="section">
          <a-alert :type="comparison.comparability==='comparable'?'success':'warning'" :message="comparisonText(comparison.comparability)" show-icon />
          <ul><li v-for="reason in comparison.reasons" :key="reason">{{ reason }}</li></ul>
          <a-table :data-source="comparison.cases" :columns="compareColumns" row-key="id" :pagination="false" size="small" :scroll="{x:1000}">
            <template #bodyCell="{column,record}">
              <template v-if="column.key==='conditions'">
                <div>温度 {{ temperature(record) }} · 时间 {{ record.time_hours ?? '未报告' }} h</div>
                <div v-for="(input,i) in record.inputs" :key="i" class="component"><a-tag>{{ roleText(input.role) }}</a-tag>
                  <img v-if="input.smiles" class="structure" :src="structureUrl(input.smiles)" alt="组分结构" loading="lazy" />
                  <div><b>{{ input.display_name || input.name || '未命名组分' }}</b><p>{{ formatAmount(input.amount) }}</p><details><summary>结构标识</summary><span>{{ input.smiles }}</span></details></div></div>
              </template>
              <span v-else-if="column.key==='result'">{{ record.yield_value ?? '未明确' }} · {{ record.yield_kind }}</span>
              <a v-else-if="column.key==='evidence'" @click="openObject(record.evidence_id)">查看依据</a>
            </template>
          </a-table>
          <p class="muted" v-for="note in comparison.limitations" :key="note">{{ note }}</p>
        </a-card>
      </a-tab-pane>
      <a-tab-pane key="saved" tab="已保存比较">
        <a-list :data-source="saved" bordered><template #renderItem="{item}"><a-list-item>
          <a @click="showSaved(item)">{{ item.label }}</a><span>{{ item.created_at }}</span>
          <a-tag v-if="item.stale" color="orange">数据已更新，需重算</a-tag><a-button size="small" @click="openObject(item.id)">展开关联</a-button>
        </a-list-item></template></a-list>
        <a-empty v-if="!saved.length" description="选择案例比较后，可以保存并在这里复用。" />
        <a-button v-if="savedTotal>saved.length" @click="loadSaved(true)">加载更多</a-button>
      </a-tab-pane>
      <a-tab-pane key="evidence" tab="文献与证据">
        <a-card title="接入文献正文或实验补充材料" size="small"><a-space wrap>
          <a-input v-model:value="documentSource" placeholder="DOI、来源链接或文件说明" style="width:360px" />
          <a-upload :show-upload-list="false" accept=".pdf,.txt" :custom-request="upload"><a-button :loading="uploading">上传 PDF / 文本</a-button></a-upload>
        </a-space><p class="muted">保留原文件、页码、摘录和校验值。扫描件需先 OCR，当前不自动识别化学结构图片。</p></a-card>
        <a-space class="toolbar"><a-input-search v-model:value="evidenceQuery" placeholder="检索原文关键词" style="width:330px" @search="findEvidence" /><a-button :loading="answering" :disabled="!evidenceQuery.trim()" @click="generateAnswer">基于证据回答</a-button></a-space>
        <a-alert v-if="answer" type="info" :message="answer" />
        <a-list :data-source="evidenceHits" bordered><template #renderItem="{item}"><a-list-item><div><a @click="openObject(item.evidence_id)">{{ item.label }} · 第 {{ item.page }} 页</a><p class="excerpt">{{ item.text }}</p></div></a-list-item></template></a-list>
      </a-tab-pane>
      <a-tab-pane key="sources" tab="数据来源"><a-list :data-source="datasets" bordered><template #renderItem="{item}"><a-list-item><div><b>{{ item.name }}</b><p>许可 {{ item.license }} · 版本 {{ item.revision }}</p><a :href="item.source_url" target="_blank" rel="noopener noreferrer">查看公开来源</a></div></a-list-item></template></a-list></a-tab-pane>
    </a-tabs>
    <a-drawer v-model:open="drawer" :title="detail?.label || '详情'" width="720">
      <template v-if="detail">
        <a-alert v-if="detail.stale" type="warning" message="比较依赖的数据已更新，请重新计算。" />
        <template v-if="detail.type_id==='evidence'">
          <p>证据类型：{{ detail.payload.level==='structured_source_record'?'结构化源记录':'原文摘录' }}</p><p>来源：{{ detail.payload.source_ref }}</p><p v-if="detail.payload.page">原文第 {{ detail.payload.page }} 页</p><p class="excerpt">{{ detail.payload.excerpt }}</p>
          <a v-if="safeUrl(detail.payload.source_url)" :href="detail.payload.source_url" target="_blank" rel="noopener noreferrer">打开源记录</a>
          <p v-if="detail.payload.document_id"><a :href="documentUrl(detail.payload.document_id)" target="_blank" rel="noopener noreferrer">打开原始文献</a></p><p class="muted">源记录引用与原文核验是不同证据层级。</p>
        </template>
        <template v-else-if="detail.type_id==='reaction_case'">
          <p>{{ detail.payload.dataset_name }}</p><p>来源：{{ detail.payload.publication?.doi || detail.payload.publication?.publication_url }}</p>
          <a-button @click="openObject(detail.payload.evidence_id)">查看源记录依据</a-button><a-divider>确认当前版本的语义</a-divider>
          <a-input v-model:value="reviewer" placeholder="审核者姓名" class="section" /><a-textarea v-model:value="reviewReason" placeholder="已核对的内容、确认口径或驳回原因" class="section" />
          <a-space class="section"><a-button :disabled="!reviewer.trim()||!reviewReason.trim()" @click="review('approved')">确认</a-button><a-button danger :disabled="!reviewer.trim()||!reviewReason.trim()" @click="review('rejected')">驳回</a-button></a-space>
        </template>
        <a-divider>关联对象</a-divider><a-list :data-source="links" size="small" bordered><template #renderItem="{item}"><a-list-item><span>{{ linkText(item.link_type_id) }}</span><a @click="openObject(item.other_ref.id)">{{ item.other_object?.label || '关联对象' }}</a></a-list-item></template></a-list>
        <a-button v-if="linkTotal>links.length" class="section" @click="loadLinks(true)">展开更多关联</a-button>
      </template>
    </a-drawer>
  </div>
</template>
<script setup lang="ts">
import {onMounted,ref,reactive,watch} from 'vue'
import {message} from 'ant-design-vue'
import http from '@/api/http'
import {useProjectStore} from '@/stores/project'
const ps=useProjectStore()
const tab=ref('cases'),loading=ref(false),importing=ref(false),comparing=ref(false),saving=ref(false)
const items=ref<any[]>([]),total=ref(0),page=ref(1),selected=ref<number[]>([]),comparison=ref<any>(null)
const saved=ref<any[]>([]),savedTotal=ref(0),datasets=ref<any[]>([]),drawer=ref(false),detail=ref<any>(null),links=ref<any[]>([]),linkTotal=ref(0)
const reviewer=ref(''),reviewReason=ref(''),uploading=ref(false),documentSource=ref(''),evidenceQuery=ref(''),evidenceHits=ref<any[]>([]),answer=ref(''),answering=ref(false)
const query=reactive<any>({q:'',smiles:''})
const families=[{value:'C–N coupling',label:'C–N 偶联'},{value:'Suzuki',label:'Suzuki 偶联'},{value:'Minisci',label:'Minisci'}]
const statuses=[{value:'approved',label:'已审核'},{value:'unreviewed',label:'待审核'},{value:'rejected',label:'已驳回'}]
const columns=[{title:'案例',key:'name',width:270},{title:'家族',dataIndex:'family'},{title:'温度 °C',key:'temperature'},{title:'时间 h',key:'time'},{title:'测量值与口径',key:'yield'},{title:'审核',key:'review'},{title:'底物相似度',key:'similarity'}]
const compareColumns=[{title:'案例',dataIndex:'label',width:210},{title:'条件与参与物',key:'conditions',width:520},{title:'测量',key:'result'},{title:'证据',key:'evidence'}]
const translate=(map:Record<string,string>,s:string)=>map[s]||s
const statusText=(s:string)=>translate({approved:'已审核',unreviewed:'待审核',rejected:'已驳回'},s)
const comparisonText=(s:string)=>translate({comparable:'当前口径下可比较',partially_comparable:'部分可比，请核对以下差异',not_comparable:'不可直接比较收率'},s)
const roleText=(s:string)=>translate({REACTANT:'反应物',PRODUCT:'产物',SOLVENT:'溶剂',CATALYST:'催化剂',REAGENT:'试剂',INTERNAL_STANDARD:'内标'},s)
const linkText=(s:string)=>translate({supported_by:'证据依据',compares_case:'比较案例',generated_by:'生成记录',answers_query:'回答问题',has_measurement:'测量结果',review_of:'审核对象',excerpt_of:'文献来源'},s)
const safeUrl=(s:string)=>typeof s==='string'&&/^https?:\/\//i.test(s)
const documentUrl=(id:number)=>`/api/documents/${id}/file?project=${encodeURIComponent(ps.current)}`
const structureUrl=(smiles:string)=>`/api/structures/depict.svg?smiles=${encodeURIComponent(smiles)}`
const temperature=(r:any)=>r.temperature_c??(r.conditions?.temperature?.control?.type==='AMBIENT'?'环境温度':'未报告')
const formatAmount=(a:any)=>a?Object.entries(a).filter(([,v]:[string,any])=>v&&typeof v==='object'&&v.value!=null).map(([,v]:[string,any])=>`${v.value} ${translate({MICROMOLE:'μmol',MILLIMOLE:'mmol',MOLE:'mol',MICROLITER:'μL',MILLILITER:'mL',GRAM:'g',MILLIGRAM:'mg'},v.units||'')}`).join(' · '):'用量未报告'
function parameters(){return Object.fromEntries(Object.entries(query).filter(([,v])=>v!==undefined&&v!==null&&v!==''))}
function selectRows(keys:any[]){selected.value=keys.map(Number)}
async function search(reset=false){if(reset)page.value=1;loading.value=true;try{const {data}=await http.get('/api/reaction-cases/search',{params:{...parameters(),page:page.value,page_size:20}});items.value=data.data.items;total.value=data.data.total}finally{loading.value=false}}
function changePage(p:number){page.value=p;search()}
async function compare(){comparing.value=true;try{const {data}=await http.post('/api/comparisons/preview',{case_ids:selected.value,query:parameters()});comparison.value=data.data}finally{comparing.value=false}}
async function save(){saving.value=true;try{const {data}=await http.post('/api/comparisons',{case_ids:comparison.value.case_ids,query:comparison.value.query,request_key:crypto.randomUUID()});if(data.ok){message.success('比较和证据引用已保存');await loadSaved()}}finally{saving.value=false}}
async function loadSaved(more=false){const {data}=await http.get('/api/semantic/objects',{params:{type_id:'comparison',page:more?Math.floor(saved.value.length/20)+1:1}});saved.value=more?[...saved.value,...data.data.items]:data.data.items;savedTotal.value=data.data.total}
function showSaved(item:any){comparison.value=item.payload;tab.value='cases';if(item.stale)message.warning('依赖已更新，请重新比较')}
async function loadSources(){const {data}=await http.get('/api/source-datasets');datasets.value=data.data}
async function importPilot(){importing.value=true;try{const {data}=await http.post('/api/source-datasets/import-pilot',{});message.success(`新增 ${data.data.imported}，已存在 ${data.data.skipped}`);await Promise.all([search(true),loadSources()])}finally{importing.value=false}}
async function openObject(id:number){const {data}=await http.get(`/api/semantic/objects/${id}`);detail.value=data.data;links.value=[];reviewReason.value='';drawer.value=true;await loadLinks()}
async function loadLinks(more=false){const {data}=await http.get(`/api/semantic/objects/${detail.value.id}/links`,{params:{page:more?Math.floor(links.value.length/20)+1:1}});links.value=more?[...links.value,...data.data.items]:data.data.items;linkTotal.value=data.data.total}
async function review(decision:string){await http.post('/api/reviews',{object_id:detail.value.id,object_revision:detail.value.revision,decision,reviewer:reviewer.value,reason:reviewReason.value});message.success('审核决定已记录');await openObject(detail.value.id);await Promise.all([search(),loadSaved()])}
async function upload(options:any){uploading.value=true;try{const file=options.file as File;const pdf=file.name.toLowerCase().endsWith('.pdf');const content=await new Promise<string>((resolve,reject)=>{const reader=new FileReader();reader.onerror=reject;reader.onload=()=>resolve(String(reader.result));pdf?reader.readAsDataURL(file):reader.readAsText(file)});const {data}=await http.post('/api/documents',{name:file.name,source_ref:documentSource.value||file.name,format:pdf?'pdf':'text',content:pdf?content.split(',')[1]:content});message.success('文献已接入');options.onSuccess?.(data)}finally{uploading.value=false}}
async function findEvidence(){const {data}=await http.get('/api/evidence/search',{params:{q:evidenceQuery.value}});evidenceHits.value=data.data.items;answer.value=''}
async function generateAnswer(){answering.value=true;try{const {data}=await http.post('/api/research/answer',{q:evidenceQuery.value,generate:true});await findEvidence();answer.value=data.data.answer}finally{answering.value=false}}
watch(()=>ps.current,()=>{selected.value=[];comparison.value=null;detail.value=null;drawer.value=false;evidenceHits.value=[];answer.value='';Promise.all([search(true),loadSaved(),loadSources()])})
onMounted(()=>Promise.all([search(),loadSaved(),loadSources()]))
</script>
<style scoped>
.workspace{max-width:1500px;margin:auto}.heading{display:flex;align-items:center;justify-content:space-between;gap:16px}.heading h2{margin:0;color:#173d42}.heading p,.muted{color:#64748b}.toolbar{display:flex;align-items:center;justify-content:space-between;margin:16px 0;gap:12px;flex-wrap:wrap}.section{margin-top:16px}.component{display:flex;gap:6px;align-items:flex-start;margin:6px 0;overflow-wrap:anywhere}.component span{font-size:12px}.structure{width:120px;height:75px;object-fit:contain;background:#fff;border-radius:6px}.component p{margin:3px 0}.component details{font-size:11px;color:#64748b;max-width:260px}.excerpt{white-space:pre-wrap;line-height:1.8;overflow-wrap:anywhere;margin-top:12px}small{color:#64748b}
</style>
