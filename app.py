import json, re, uuid, logging
import streamlit as st
from google.oauth2.service_account import Credentials
from google.auth.transport.requests import AuthorizedSession

def score(q):
    a,b,c,d=q
    if any(type(v)!=int or not 0<=v<=4 for v in q):
        raise ValueError()
    s=[a,4-b,4-c,d]
    return s+[sum(s)]

def save(key,q,retry):
    sid=st.secrets['sheet_id'].strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]+',sid):
        raise ValueError()
    info=json.loads(st.secrets['service_json'])
    cred=Credentials.from_service_account_info(info,scopes=['https://www.googleapis.com/auth/spreadsheets'])
    url=f'https://sheets.googleapis.com/v4/spreadsheets/{sid}/values/PSS4!'
    with AuthorizedSession(cred) as session:
        if retry:
            r=session.get(url+'A2:A',timeout=12)
            r.raise_for_status()
            if [key] in r.json().get('values',[]): return
        r=session.post(url+'A1:J:append',params={'valueInputOption':'RAW','insertDataOption':'INSERT_ROWS'},
                       json={'values':[[key,*q,*score(q)]]},timeout=15)
        r.raise_for_status()
        if r.json()['updates']['updatedCells']!=10: raise ValueError()

st.set_page_config(page_title='나의 마음 들여다보기',layout='centered')
st.markdown("""<style>.stApp{background:#eaf9f6;color:#0a2344}h1,h2,h3,p,label{color:#0a2344!important;word-break:keep-all}div[data-testid="stVerticalBlockBorderWrapper"]{background:#fff}button[kind="primary"]{background:#006d70;border:0}button[kind="primary"] p{color:white!important}footer{display:none}</style>""",unsafe_allow_html=True)
st.markdown('**홍성고등학교 · 질문톡톡 진로콘서트**')
state=st.session_state
opts=['전혀 없었다','거의 없었다','가끔 있었다','꽤 자주 있었다','매우 자주 있었다']
try:
    mode=st.secrets['mode']
    questions=st.secrets['questions']
    if len(questions)!=4: raise ValueError()
except Exception:
    mode='closed'
if mode not in ['test','live']:
    st.info('지금은 설문 참여 시간이 아닙니다.')
    st.stop()
if mode=='test': st.warning('연습 모드 · 구글시트에 저장되지 않습니다.')
def pick(i,v):
    if state.step==i:
        state.answers=state.answers[:i]+[v]
        state.step=i+1

def back():
    state.step=max(0,state.step-1)
    state.answers=state.answers[:state.step]

def diagnose(exc):
    response=getattr(exc,"response",None)
    status=getattr(response,'status_code',0)
    tag={400:"CHECK_PSS4_TAB",403:"CHECK_FILE_EDITOR_OR_PROTECTED_RANGE",404:"CHECK_SHEET_ID",429:"QUOTA"}.get(status,"CHECK_JSON_OR_CONNECTION")
    try:
        error=response.json()['error']
        for item in error.get('details',[]):
            if item.get('reason') in ('SERVICE_DISABLED','ACCESS_TOKEN_SCOPE_INSUFFICIENT','RATE_LIMIT_EXCEEDED','CONSUMER_INVALID'):
                tag=item['reason']
        if "protected" in error.get('message','').lower(): tag="PROTECTED_RANGE"
    except Exception:
        pass
    logging.getLogger("pss4").error("PSS4 Sheets HTTP %s %s %s",status,tag,type(exc).__name__)

if state.get('done'):
    st.success('참여해 주셔서 감사합니다. 창을 닫아 주세요.')
elif 'result' in state:
    q=state.result
    total=score(q)[-1]
    if state.get('unsaved'): st.info('추가 제출 없이 내 결과만 표시합니다.')
    st.title('나의 스트레스 측정 결과')
    st.header(f'{total}점 / 16점')
    st.progress(total/16)
    st.write('점수가 높을수록 지난 한 달 동안 스트레스를 더 많이 느꼈다는 뜻이에요. 이 점수만으로 건강 상태를 판단할 수는 없어요.')
    with st.container(border=True):
        st.subheader('내가 선택한 답')
        for label,v in zip(['중요한 일을 통제하기 어렵다는 느낌','문제를 해결할 자신감','일이 원하는 대로 풀린다는 느낌','어려움이 쌓여 감당하기 벅찬 느낌'],q):
            st.write(f'{label} · **{opts[v]}**')
    with st.expander('내 점수는 어떻게 계산했나요?'):
        st.write('응답 순서대로 0~4점이에요. 긍정적인 경험을 묻는 2번과 3번은 4에서 응답 점수를 빼요.')
        st.write(f'{q[0]} + (4 − {q[1]}) + (4 − {q[2]}) + {q[3]} = {total}점')
    st.subheader('잠시 생각해 볼까요?')
    st.write('최근 가장 부담스러웠던 일은 무엇인가요? 그때 나에게 힘이 된 사람이나 행동이 있었나요?')
    st.write('힘든 마음이 계속된다면 믿을 만한 어른이나 학교 상담 선생님과 이야기해 보세요.')
    if st.button('결과 화면 닫기'):
        state.clear()
        state.done=True
        st.rerun()
else:
    st.title('나의 마음 들여다보기')
    if 'step' not in state:
        state.step=0
        state.answers=[]
    i=state.step
    st.progress(i/4,text=f'{i} / 4문항 완료 · {i*25}%')
    if i<4:
        st.write('지난 한 달 동안 얼마나 자주 이렇게 느꼈나요?')
        with st.container(border=True):
            st.caption(f'문항 {i+1} / 4')
            st.subheader(questions[i])
            for v,label in enumerate(opts):
                st.button(label,key=f'answer_{i}_{v}',on_click=pick,args=(i,v),use_container_width=True)
        if i: st.button('← 이전 문항',on_click=back)
    else:
        q=state.answers
        retry='pending' in state
        if not retry:
            st.subheader('네 문항에 모두 답했어요.')
            if mode=='live': st.caption('제출한 응답과 점수는 강사의 비공개 구글시트에 저장됩니다.')
        else:
            st.warning('제출을 확인하지 못했어요. 다시 시도하거나 내 결과만 확인할 수 있어요.')
        if st.button('다시 제출하기' if retry else '제출하기',type='primary',use_container_width=True):
            if not retry:
                state.req=uuid.uuid4().hex
                state.pending=True
            try:
                if mode=='live':
                    with st.spinner('제출 중…'): save(state.req,q,retry)
            except Exception as e:
                diagnose(e)
            else:
                state.result=q
                del state.pending
            st.rerun()
        if retry:
            if st.button('내 결과만 보기',use_container_width=True):
                state.unsaved=True
                state.result=q
                st.rerun()
        else:
            st.button('← 이전 문항',on_click=back)
st.markdown('<div style="text-align:center;color:#47656a;font-size:13px;margin:32px 0">PSS-4 · Cohen et al. (1983) · 교육용 번역<br>© 2026 이성덕. All rights reserved.</div>',unsafe_allow_html=True)
