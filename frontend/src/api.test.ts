import {describe,it,expect,vi,afterEach} from 'vitest';
import {api,japanDate,setCsrf} from './api';
afterEach(()=>vi.unstubAllGlobals());
describe('API client',()=>{
 it('sends CSRF on same origin request',async()=>{const fetchMock=vi.fn().mockResolvedValue({ok:true,json:async()=>({ok:true})});vi.stubGlobal('fetch',fetchMock);setCsrf('fixture');await api('/settings','PATCH',{provider:'mock'});expect(fetchMock.mock.calls[0][1].headers['X-CSRF-Token']).toBe('fixture');expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/settings')});
 it('surfaces sanitized server error',async()=>{vi.stubGlobal('fetch',vi.fn().mockResolvedValue({ok:false,json:async()=>({error:{message:'入力エラー'}})}));await expect(api('/settings')).rejects.toThrow('入力エラー')});
 it('formats JST week boundary',()=>expect(japanDate('2026-12-20T15:00:00Z')).toContain('2026/12/21'));
});
