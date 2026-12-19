import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it} from 'vitest';
import {checks,ReviewPanel,VersionDiff} from './Content';

const revision={id:'r',revision_no:2,title:'現行',body:'本文 <script>危険</script>',claims:[],disclosure:'',unknowns:[],risk_flags:[],link_ids:[],state:'review',content_hash:'hash',issues:['POLICY_CHANGED'],approval_valid:false,reviews:[]};
const props={revision,validation:{id:'v',result:'pass',issues:[]},checked:{},reason:'',busy:false,onCheck:()=>{},onReason:()=>{},onReview:()=>{},onWithdraw:()=>{}};
it('044: exposes version and issues, disables approval until all ten checks and return until reason',()=>{
 const initial=renderToStaticMarkup(<ReviewPanel {...props}/>);
 expect(initial).toContain('第2版');expect(initial).toContain('POLICY_CHANGED');
 expect(initial.match(/type="checkbox"/g)).toHaveLength(10);
 expect(initial).toContain('disabled="">承認する');expect(initial).toContain('disabled="">差戻す');
 const ready=renderToStaticMarkup(<ReviewPanel {...props} checked={Object.fromEntries(Object.keys(checks).map(k=>[k,true]))} reason="修正"/>);
 expect(ready).not.toContain('disabled="">承認する');expect(ready).not.toContain('disabled="">差戻す');
 const approved=renderToStaticMarkup(<ReviewPanel {...props} revision={{...revision,state:'approved',approval_valid:true}} reason="誤承認"/>);
 expect(approved).toContain('承認を取り消す');expect(approved).not.toContain('disabled="">承認を取り消す');
});
it('044: renders old and current revisions as escaped text',()=>{
 const html=renderToStaticMarkup(<VersionDiff previous={{...revision,revision_no:1,title:'旧版',body:'旧本文'}} current={revision}/>);
 expect(html).toContain('旧版');expect(html).toContain('現行');expect(html).toContain('旧本文');expect(html).toContain('&lt;script&gt;');expect(html).not.toContain('<script>');
});
