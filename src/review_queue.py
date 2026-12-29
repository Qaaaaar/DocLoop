"""回流工作台。预测快照只读，人工校正单独留存，经 Label Studio 公开 API 提交。"""
import base64
import io
import json
import math
from flask import abort, jsonify, request, send_file, send_from_directory
from PIL import Image
from studio import ROOT, STATE, API, api, digest, parse, prediction, results, read


def latest(c, row):
    return c.execute('''SELECT * FROM review_log WHERE event=? AND snap=?
                        ORDER BY revision DESC LIMIT 1''', (row['id'], row['snap'])).fetchone()


def record(c, row, boxes, remote, pending, stamp, *, reopened=False):
    c.execute('''INSERT INTO review_log(event,snap,boxes,remote,pending,saved)
                 VALUES(?,?,?,?,?,?)''', (row['id'], row['snap'], json.dumps(boxes, ensure_ascii=False),
                                          remote, int(pending), stamp))
    c.execute('UPDATE reports SET done=? WHERE id=?', (int(not pending and not reopened), row['id']))


def reconcile(c, row, snapshot, pid, tid, stamp, accept_remote=False):
    """先比对远端任务归属和版本，网络重试不重复提交，外部改动不自动覆盖。"""
    task = api('GET', f'/api/tasks/{tid}/')
    meta = task['data']
    if (task['project'], meta.get('event'), meta.get('snapshot'), meta.get('key')) != (
            pid, row['id'], row['snap'], row['hash']):
        raise ValueError('任务与本机快照不匹配')
    ann = max((a for a in task['annotations'] if not a.get('was_cancelled')),
              key=lambda a: a['id'], default=None)
    w, h = snapshot['w'], snapshot['h']
    edit = latest(c, row)
    remote = digest([ann['id'], ann['result']]) if ann else ''
    if edit and edit['pending'] and not accept_remote:
        boxes = json.loads(edit['boxes'])
        # 容许百分比坐标往返转换的舍入误差。
        payload = results(boxes, w, h)
        if not ann or parse(ann['result'], w, h) != parse(payload, w, h):
            if edit['remote'] != remote:
                return False
            # 新建标注保留前一版。导出脚本取编号最大的未取消标注。
            ann = api('POST', f'/api/tasks/{tid}/annotations/', json={'result': payload})
            remote = digest([ann['id'], ann['result']])
        record(c, row, boxes, remote, False, stamp)
    elif ann and (not edit or edit['remote'] != remote or edit['pending']):
        record(c, row, parse(ann['result'], w, h), remote, False, stamp)
    elif not ann and (row['done'] or accept_remote):
        # 平台撤回了标注，重新进入复核，原校正仍可查。
        record(c, row, json.loads(edit['boxes']) if edit else snapshot['boxes'], '', False, stamp, reopened=True)
    return True


def checked_boxes(value, w, h):
    if not isinstance(value, list) or len(value) > 1000:
        abort(400)
    out = []
    for box in value:
        if not isinstance(box, dict):
            abort(400)
        coords, text = box.get('xyxy'), box.get('text', '')
        if (not isinstance(coords, list) or len(coords) != 4 or
                not all(type(n) in (float, int) and 0 <= n <= max(w,h) and math.isfinite(n) for n in coords)
                or not isinstance(text, str) or len(text) > 256):
            abort(400)
        x, y, r, b = coords
        if not (x < r <= w and y < b <= h):
            abort(400)
        out.append(dict(xyxy=coords, text=text.strip()))
    return out


def install(app, db, lock, snap, now, syncsafe):
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS review_log(
            revision INTEGER PRIMARY KEY,event TEXT,snap TEXT,boxes TEXT,
            remote TEXT,pending INTEGER,saved TEXT);
        CREATE INDEX IF NOT EXISTS review_by_task ON review_log(event,snap,revision);
        CREATE TABLE IF NOT EXISTS vote_link(snap TEXT,kind TEXT,event TEXT,PRIMARY KEY(snap,kind));
        """)
        # 兼容原系统保存的历史反馈，不修改旧表或预测文件。
        for sid, kind in c.execute("""SELECT snap,kind FROM votes WHERE kind!='正确'
                                    EXCEPT SELECT snap,kind FROM vote_link""").fetchall():
            try:
                event = digest([snap(sid)['hash'], kind])
            except FileNotFoundError:
                continue
            c.execute('INSERT OR IGNORE INTO vote_link VALUES(?,?,?)', (sid, kind, event))

    def get_row(c, event):
        row = c.execute('SELECT rowid AS no,* FROM reports WHERE id=?', (event,)).fetchone()
        if not row:
            abort(404)
        return row

    def describe(c, r, detail=False):
        edit = latest(c, r)
        shot = snap(r['snap'])
        obj = dict(r)
        obj.update(model=shot['model'], dataset=shot['dataset'], sample=shot.get('sample'),
                   revision=edit['revision'] if edit else 0, unsent=bool(edit and edit['pending']),
                   saved=edit['saved'] if edit else None)
        if detail:
            obj.update(snapshot=shot, edit=json.loads(edit['boxes']) if edit else None)
            notes = []
            for v in c.execute('''SELECT v.* FROM votes v JOIN vote_link l USING(snap,kind)
                                  WHERE l.event=? ORDER BY v.created DESC''', (r['id'],)):
                note = dict(v)
                try:
                    note['model'] = snap(v['snap'])['model']
                except FileNotFoundError:
                    note['model'] = '未知'
                notes.append(note)
            obj.update(notes=notes)
        return obj

    @app.get('/queue')
    def review_page():
        return send_from_directory(ROOT/'web', 'queue.html')

    @app.get('/api/queue')
    def listing():
        with db() as c:
            rows = c.execute('SELECT rowid AS no,* FROM reports ORDER BY done,priority DESC,created DESC').fetchall()
            path = STATE/'feedback_project.json'
            url = API + (f"/projects/{read(path)['id']}/data" if path.exists() else '')
            return jsonify(items=[describe(c,r) for r in rows], studio=url)

    @app.get('/api/queue/<event>')
    def detail(event):
        with db() as c:
            return jsonify(describe(c, get_row(c,event), True))

    @app.post('/api/queue/<event>')
    def save(event):
        data = request.get_json()
        with lock, db() as c:
            row = get_row(c,event)
            old = latest(c,row)
            if data.get('snap') != row['snap'] or data.get('revision') != (old['revision'] if old else 0):
                return {'error':'此任务已更新，请刷新页面后重新核对。'},409
            shot = snap(row['snap'])
            if data.get('acceptRemote') is True:
                if not row['task'] or not old or not old['pending']:
                    abort(409)
                try:
                    reconcile(c,row,shot,read(STATE/'feedback_project.json')['id'],row['task'],now(),True)
                except Exception:
                    return {'error':'无法读取平台标注，本地校正仍保留。'},503
                return jsonify(synced=True, done=bool(get_row(c,event)['done']))
            boxes = checked_boxes(data.get('boxes'),shot['w'],shot['h'])
            record(c,row,boxes,old['remote'] if old else '',True,now())
            c.commit()  # 即使标注服务离线，重启后也能继续同步。
            ok = syncsafe(event)
            return jsonify(synced=ok, done=bool(get_row(c,event)['done']))

    @app.get('/api/queue/<event>/original')
    def original(event):
        with db() as c:
            shot = snap(get_row(c,event)['snap'])
        path = STATE/'original'/shot['raw_sha']
        with Image.open(path) as im:
            ext = {'JPEG':'jpg','PNG':'png','WEBP':'webp'}.get(im.format,'bin')
        return send_file(path,as_attachment=True,download_name=f"DocLoop-{shot['id'][:8]}.{ext}")

    @app.get('/api/queue/export.json')
    def export_queue():
        # 与标注平台协议一致。独立嵌入方向已校正的底图，未确认的校正不进入 annotations。
        tasks = []
        with db() as c:
            for r in c.execute('SELECT rowid AS no,* FROM reports ORDER BY done,priority DESC'):
                row = describe(c,r,True)
                s = row['snapshot']
                w,h = s['w'],s['h']
                raw = (STATE/'images'/(s['hash']+'.jpg')).read_bytes()
                note = r['kind']+' · 优先级 '+str(r['priority'])+' · '+' / '.join(v['fix'] for v in row['notes'])
                data = dict(event=r['id'], snapshot=r['snap'], key=s['hash'], note=note,
                            image='data:image/jpeg;base64,'+base64.b64encode(raw).decode('ascii'))
                labels = [dict(result=results(row['edit'],w,h))] if row['done'] and row['edit'] is not None else []
                tasks.append(dict(data=data,predictions=[prediction(s['boxes'],w,h,s['model'])],annotations=labels))
        return send_file(io.BytesIO(json.dumps(tasks,ensure_ascii=False).encode()),mimetype='application/json',
                         as_attachment=True,download_name='DocLoop-queue.json')
