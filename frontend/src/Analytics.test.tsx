import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it} from 'vitest';
import {SummaryView} from './Analytics';

const base={period_start:'2026-12-14',period_end:'2026-12-21',groups:[],commissions:{},costs_jpy:{actual:null,estimated:null,reserved:null,cancelled:null},cost_sources:[],net_jpy:null,work_minutes:null,published_count:0,needs_review:0,errors:[],coverage_complete:false};
it('065: empty and missing values are distinct from measured zero',()=>{
 const html=renderToStaticMarkup(<SummaryView data={base}/>);
 expect(html).toContain('成果データがありません（未入力）');expect(html).toContain('N/A');
 expect(html).toContain('<strong>0</strong>');
});
it('065: shows unit, error, source and partial data without silently filling missing values',()=>{
 const html=renderToStaticMarkup(<SummaryView data={{...base,errors:[{id:'j',type:'generate',state:'failed',error_code:'MOCK_AMBIGUOUS'}],groups:[{
 provider_id:'p',provider_name:'Fixture',currency:'JPY',scope:'provider_total',coverage_complete:false,excluded_partial:1,excluded_detail:0,
 values:{impressions:null,clicks:0,orders:null,approved_orders:null,commission_minor:0},
 complete_fields:{impressions:false,clicks:false,orders:false,approved_orders:false,commission_minor:false},ctr:null,conversion_rate:null,
 sources:[{source_ref:'根拠 <script>',imported_at:'2026-12-20T00:00:00Z',period_start:'2026-12-14',period_end:'2026-12-15',scope_key:'provider_total'}]
 }]}}/>);
 expect(html).toContain('N/A（欠測あり）');expect(html).toContain('0（欠測あり）');
 expect(html).toContain('MOCK_AMBIGUOUS');expect(html).toContain('根拠 &lt;script&gt;');expect(html).not.toContain('<script>');
});
