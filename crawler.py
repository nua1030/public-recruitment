"""Archive recruitment notices from fixed Korean public-sector boards."""

import io
import os
import re
import subprocess
import tempfile
import time
import zipfile
from datetime import date
from urllib.parse import parse_qs, urljoin, urlsplit

import requests
from bs4 import BeautifulSoup
import archive
import hwp_text

KEIS_BOARD = 'https://www.keis.or.kr/keis/ko/bbs/236/'
KEPENC_URL = 'https://www.kepco-enc.com/board.es?mid=a10106020100&bid=0002&act=view&list_no=45062'
DATE = r'(\d{4})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})'


def iso_date(year, month, day):
    try:
        return date(int(year), int(month), int(day)).isoformat()
    except ValueError:
        return None


def extract_date(text):
    match = re.search(DATE, text)
    return iso_date(*match.groups()) if match else None


def extract_period(text):
    clean = re.sub(r'\([가-힣]\)', '', text)
    matches = re.findall(r'(\d{1,4})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})', clean)
    if not matches:
        return None, None
    
    start_date = None
    end_date = None
    for line in clean.splitlines():
        if '접수기간' in line or '공고기간' in line or '~' in line:
            line_matches = re.findall(r'(\d{0,4})\s*[.\-/년]?\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})', line)
            valid_m = [(y or '2026', m, d) for y, m, d in line_matches if m and d]
            if len(valid_m) >= 2:
                y1, m1, d1 = valid_m[0]
                y2, m2, d2 = valid_m[1]
                start_date = iso_date(y1, m1, d1)
                end_date = iso_date(y2, m2, d2)
                break
            elif len(valid_m) == 1 and ('~' in line or '마감' in line or '까지' in line):
                end_date = iso_date('2026', valid_m[0][1], valid_m[0][2])
                
    if not start_date and matches:
        y, m, d = matches[0]
        start_date = iso_date(y or '2026', m, d)
    if not end_date and len(matches) >= 2:
        y, m, d = matches[1]
        end_date = iso_date(y or '2026', m, d)
    elif not end_date and matches:
        y, m, d = matches[-1]
        end_date = iso_date(y or '2026', m, d)
    return start_date, end_date


def parse_keis_list(html):
    soup = BeautifulSoup(html, 'html.parser')
    notices = []
    for link in soup.select('td.cell-subject a[href]'):
        target = urlsplit(urljoin(KEIS_BOARD, link['href']))
        post, = parse_qs(target.query).get('pstSn', [''])[:1]
        title = link.get_text(' ', strip=True)
        compact = re.sub(r'\s+', '', title)
        if (target.netloc != 'www.keis.or.kr' or target.path != '/keis/ko/bbs/236/detail.do'
                or not re.fullmatch(r'[0-9]{1,12}', post)):
            continue
        if re.search(r'(?:결과|합격자|합격발표|시험장소|면접일정)', compact):
            continue
        if not re.search(r'채용공고|채용.*(?:공고|모집)|공개모집|초빙|계약직|공무직', compact):
            continue
        posted = link.find_parent('tr').select_one('.cell-last')
        notices.append({'notice_id': f'KEIS-{post}', 'source_type': 'KEIS', 'institution': '한국고용정보원',
                        'title': title, 'employment_type': None, 'region': None,
                        'posted_date': extract_date(posted.get_text()) if posted else None, 'deadline': None,
                        'original_url': f'{KEIS_BOARD}detail.do?pstSn={post}'})
    return notices


def parse_detail(notice, html_input):
    if isinstance(html_input, bytes):
        html = html_input.decode('utf-8', errors='replace')
    else:
        html = html_input
    soup = BeautifulSoup(html, 'html.parser')
    source = notice.get('source_type')
    if source == 'KEIS':
        view = soup.select_one('.article-view')
        if not view:
            raise ValueError('Not a KEIS detail page')
        title_el = view.select_one('.article-subject')
        if title_el and not notice.get('title'):
            notice['title'] = title_el.get_text(strip=True)
        for tr in view.select('.article-info tr'):
            th = tr.find('th')
            td = tr.find('td')
            if th and td and '등록일' in th.get_text():
                d = extract_date(td.get_text())
                if d and not notice.get('posted_date'):
                    notice['posted_date'] = d
        body = view.select_one('.article-body')
        body_text = body.get_text('\n', strip=True) if body else view.get_text('\n', strip=True)
        _, deadline = extract_period(body_text)
        if deadline and not notice.get('deadline'):
            notice['deadline'] = deadline
        links = []
        for a in view.select('.attfile-list a[href]'):
            href = a['href']
            if 'download.do' in href:
                name_el = a.find_parent('li')
                name_span = name_el.select_one('.file-name') if name_el else None
                fname = name_span.get_text(strip=True) if name_span else (a.get_text(strip=True) or 'file.zip')
                links.append((urljoin(KEIS_BOARD, href), fname))
        return notice, {'url': notice['original_url'], 'name': f"{notice['notice_id']}.html", 'content': html.encode('utf-8') if isinstance(html, str) else html, 'text': body_text, 'media_type': 'text/html', 'error': None}, links

    elif source == 'KEPENC':
        view = soup.select_one('article.board_view')
        if not view:
            raise ValueError('Not a KEPENC detail page')
        title_el = view.select_one('.title')
        if title_el and not notice.get('title'):
            notice['title'] = title_el.get_text(strip=True)
        date_el = view.select_one('.date span')
        if date_el and not notice.get('posted_date'):
            notice['posted_date'] = extract_date(date_el.get_text())
        contents = view.select_one('.contents')
        body_text = contents.get_text('\n', strip=True) if contents else view.get_text('\n', strip=True)
        _, deadline = extract_period(body_text)
        if deadline and not notice.get('deadline'):
            notice['deadline'] = deadline
        if '근무지역' in body_text:
            for line in body_text.splitlines():
                if '근무지역' in line:
                    parts = line.split(':', 1)
                    if len(parts) > 1:
                        notice['region'] = parts[1].strip()
        if notice.get('title') and '정규직' in notice['title'] and not notice.get('employment_type'):
            notice['employment_type'] = '정규직'
        links = []
        for a in view.select('.file a[href], a.btn_line[href]'):
            href = a['href']
            if 'boardDownload.es' in href:
                li = a.find_parent('li')
                fname = 'attachment.zip'
                if li:
                    for text in li.stripped_strings:
                        if text and text != '다운로드':
                            fname = text
                            break
                links.append((urljoin(KEPENC_URL, href), fname))
        return notice, {'url': notice['original_url'], 'name': f"{notice['notice_id']}.html", 'content': html.encode('utf-8') if isinstance(html, str) else html, 'text': body_text, 'media_type': 'text/html', 'error': None}, links
    else:
        raise ValueError(f'Unknown source type: {source}')


def extract_attachment_text(media_type, content):
    """Body text for review evidence. Failures return '' and the document stays unreviewable."""
    if not content:
        return ''
    if 'pdf' in media_type or content.startswith(b'%PDF'):
        try:
            res = subprocess.run(['pdftotext', '-layout', '-', '-'], input=content, capture_output=True, timeout=15)
            if res.returncode == 0:
                return res.stdout.decode('utf-8', errors='replace')
        except Exception:
            pass
    elif content.startswith(b'\xd0\xcf\x11\xe0') and ('hwp' in media_type or media_type == 'application/octet-stream'):
        with tempfile.NamedTemporaryFile(suffix='.hwp') as tmp:
            tmp.write(content)
            tmp.flush()
            try:
                return hwp_text.extract_text(tmp.name)
            except Exception:
                return ''
    return ''


def download_attachment(session, url, referer):
    try:
        resp = session.get(url, headers={'Referer': referer}, timeout=30)
        resp.raise_for_status()
        return resp.content, None
    except Exception as e:
        return None, str(e)


def process_notice(db, session, notice, max_depth=2):
    url = notice['original_url']
    try:
        resp = session.get(url, timeout=20)
        resp.encoding = resp.apparent_encoding
        notice, detail_doc, links = parse_detail(notice, resp.content)
    except Exception as e:
        archive.crawl_error(db, url, e, notice.get('notice_id'))
        return None

    documents = [detail_doc]
    sub_docs = []

    for link_url, link_name in links:
        content, err = download_attachment(session, link_url, url)
        media_type = 'application/zip' if link_url.endswith('.zip') or (content and content.startswith(b'PK')) else 'application/octet-stream'
        text = extract_attachment_text(media_type, content) if content else ''
        if content and content.startswith(b'PK'):
            try:
                with zipfile.ZipFile(io.BytesIO(content)) as z:
                    for info in z.infolist():
                        if info.is_dir():
                            continue
                        fname = info.filename if (info.flag_bits & 2048) else info.filename.encode('cp437', errors='replace').decode('cp949', errors='replace')
                        fdata = z.read(info)
                        f_lower = fname.lower()
                        ftype = 'application/pdf' if f_lower.endswith('.pdf') else ('application/haansofthwp' if f_lower.endswith('.hwp') else 'application/octet-stream')
                        f_text = extract_attachment_text(ftype, fdata)
                        sub_docs.append({'url': f'{link_url}#{fname}', 'name': fname, 'content': fdata, 'text': f_text, 'media_type': ftype, 'error': None})
            except Exception as ze:
                pass
        documents.append({'url': link_url, 'name': link_name, 'content': content, 'text': text, 'media_type': media_type, 'error': err})

    documents.extend(sub_docs)
    return archive.save_notice(db, notice, documents)


def crawl_keis(db, session, pages=1):
    count = 0
    for page in range(1, pages + 1):
        list_url = f'{KEIS_BOARD}list.do?pageIndex={page}'
        try:
            resp = session.get(list_url, timeout=20)
            resp.encoding = resp.apparent_encoding
            notices = parse_keis_list(resp.text)
        except Exception as e:
            archive.crawl_error(db, list_url, e)
            continue
        for n in notices:
            version_id = process_notice(db, session, n)
            if version_id:
                count += 1
            time.sleep(0.3)
    return count


def crawl_kepenc(db, session):
    # Only identity is fixed; title/dates/region are read from the page so nothing is hand-entered.
    notice = {'notice_id': 'KEPENC-45062', 'source_type': 'KEPENC', 'institution': '한국전력기술',
              'title': None, 'employment_type': None, 'region': None,
              'posted_date': None, 'deadline': None, 'original_url': KEPENC_URL}
    return 1 if process_notice(db, session, notice) else 0


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Public recruitment crawler')
    parser.add_argument('--pages', type=int, default=1, help='Number of KEIS board pages to crawl')
    parser.add_argument('--kepenc', action='store_true', help='Include standalone KEPENC-45062 notice')
    parser.add_argument('--db', type=str, default=None, help='SQLite database path')
    args = parser.parse_args()

    session = requests.Session()
    session.headers.update({'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})

    with archive.connect(args.db) as db:
        if args.pages > 0:
            keis_count = crawl_keis(db, session, args.pages)
            print(f'Crawled {keis_count} KEIS notices.')
        if args.kepenc or args.pages == 0:
            kepenc_count = crawl_kepenc(db, session)
            print(f'Crawled {kepenc_count} KEPENC notice.')


if __name__ == '__main__':
    main()
