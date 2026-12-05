import unittest

import crawler


class TestKeisList(unittest.TestCase):
    def test_keeps_notices_and_corrections_but_not_selection_results(self):
        html = '''<table><tbody>
          <tr><td class="cell-subject"><a href="detail.do?pstSn=64804">서류결과) 직원 채용</a></td></tr>
          <tr><td class="cell-subject"><a href="detail.do?pstSn=64792&amp;pageIndex=2">채용공고) 직원 채용</a></td><td class="cell-last">2026.09.07</td></tr>
          <tr><td class="cell-subject"><a href="detail.do?pstSn=64791">[정정] 직원 채용 공고</a></td></tr>
          <tr><td class="cell-subject"><a href="https://example.org/detail.do?pstSn=1234">채용공고) 다른 사이트</a></td></tr>
        </tbody></table>'''
        notices = crawler.parse_keis_list(html)
        self.assertEqual([n['notice_id'] for n in notices], ['KEIS-64792', 'KEIS-64791'])
        self.assertEqual(notices[0]['posted_date'], '2026-09-07')
        self.assertEqual(notices[0]['original_url'], crawler.KEIS_BOARD + 'detail.do?pstSn=64792')


class TestDetail(unittest.TestCase):
    def test_keis_archives_original_and_chooses_download_link(self):
        html = '''<div class="article-view"><h3 class="article-subject">2026년 2차 직원 채용</h3>
          <div class="article-info"><table><tr><th>등록일</th><td>2026-09-07</td></tr></table></div>
          <ul class="attfile-list"><li><span class="file-name">공고문.zip</span>
          <a href="/keis/ko/proj/0/snp/bbs/preview.do">미리보기</a>
          <a href="/keis/ko/cmmn/download.do?fn=공고문.zip&amp;pstSn=64792">다운로드</a></li></ul>
          <div class="article-body"><p>□ 일반직5급</p><p>○ 접수기간 : 9.9.(수) ~ 9.22.(화) 16:00</p></div></div>'''.encode()
        job = {'notice_id': 'KEIS-64792', 'source_type': 'KEIS', 'posted_date': None, 'deadline': None,
               'original_url': crawler.KEIS_BOARD + 'detail.do?pstSn=64792'}
        job, document, links = crawler.parse_detail(job, html)
        self.assertEqual(job['posted_date'], '2026-09-07')
        self.assertEqual(job['deadline'], '2026-09-22')
        self.assertEqual(document['content'], html)
        self.assertIn('16:00', document['text'])
        self.assertEqual(links, [('https://www.keis.or.kr/keis/ko/cmmn/download.do?fn=공고문.zip&pstSn=64792', '공고문.zip')])

    def test_kepenc_uses_application_period_and_explicit_region(self):
        html = '''<article class="board_view"><h2 class="title">정규직 채용공고</h2>\n          <li class="date"><span>2026-09-07</span></li><div class="contents">\n          <p>3. 근무지역 : 본사(김천)</p>\n          <p>&nbsp;○ 접수기간 : 2026. 9. 14(월) ~ 2026. 9. 22(화) 11시까지</p></div>\n          <div class="file"><ul class="list"><li>1. 채용 공고.zip <a class="btn_line" href="/boardDownload.es?seq=1" title="채용 공고.zip 다운로드">다운로드</a></li></ul></div>\n          </article>'''.encode()
        job = {'notice_id': 'KEPENC-45062', 'source_type': 'KEPENC', 'posted_date': None, 'deadline': None,
               'original_url': crawler.KEPENC_URL}
        job, _, links = crawler.parse_detail(job, html)
        self.assertEqual(job['deadline'], '2026-09-22')
        self.assertEqual(job['region'], '본사(김천)')
        self.assertEqual(job['employment_type'], '정규직')
        self.assertEqual(links, [('https://www.kepco-enc.com/boardDownload.es?seq=1', '1. 채용 공고.zip')])

    def test_status_200_wrong_page_is_not_a_notice(self):
        with self.assertRaisesRegex(ValueError, 'detail'):
            crawler.parse_detail({'source_type': 'KEIS'}, b'<html>service unavailable</html>')
