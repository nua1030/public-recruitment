import tempfile
import unittest
from pathlib import Path

import archive
import app as service


class PublicApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'api.db'
        service.DB_PATH = str(self.path)
        with archive.connect(self.path) as db:
            job = dict(notice_id='KEIS-9', source_type='KEIS', institution='기관', title='공고 9',
                       posted_date='2026-01-01', deadline='2026-01-31', employment_type='정규직',
                       region='서울', original_url='https://www.keis.or.kr/keis/ko/bbs/236/detail.do?pstSn=9')
            doc = dict(url=job['original_url'], name='본문', media_type='text/html', error=None,
                       content=b'<p>x</p>', text='한국사능력검정시험 2급 1급')
            self.version = archive.save_notice(db, job, [doc])
            # A second, never-reviewed notice must stay unreviewed.
            plain = dict(job, notice_id='KEIS-10', title='공고 10', original_url=job['original_url'] + '0')
            self.plain_version = archive.save_notice(db, plain, [dict(doc, url=plain['original_url'])])

    def tearDown(self):
        self.tmp.cleanup()

    def test_jobs_are_current_archive_rows_with_collection_date(self):
        rows = service.jobs_from_archive()
        self.assertEqual(sorted(r['notice_id'] for r in rows), ['KEIS-10', 'KEIS-9'])
        self.assertTrue(rows[0]['collected_at'].startswith('20'))

    def test_jobs_without_review_have_no_calculation_rules(self):
        rule_view = service.public_rules('KEIS-10')
        self.assertEqual(rule_view['status'], 'unreviewed')
        self.assertEqual(rule_view['groups'], [])

    def test_calculation_uses_only_reviewed_items_and_rejects_free_scores(self):
        with archive.connect(self.path) as db:
            archive.publish_review(db, 'KEIS-9', self.version, 'test', True,
                [{'term': '한국사', 'kind': 'score', 'scope': '전체', 'document_id': 1, 'location': '표',
                  'quote': '한국사능력검정시험 2급 1급'}],
                [{'group': '한국사', 'calculation_type': 'SAME_EXAM_HIGHEST', 'document_id': 1, 'location': '각주',
                  'quote': '한국사능력검정시험 2급 1급',
                  'items': [{'name': '한국사능력검정시험 2급', 'score': 5}, {'name': '한국사능력검정시험 1급', 'score': 10}]}])
        result = service.calculate_public('KEIS-9', {'selected': ['한국사능력검정시험 2급', '한국사능력검정시험 1급']})
        self.assertEqual(result['total_score'], 10)
        self.assertEqual(result['applied'][0]['name'], '한국사능력검정시험 1급')
        with self.assertRaisesRegex(ValueError, '검수'):
            service.calculate_public('KEIS-9', {'selected': ['없는 자격증']})


class HistoryTest(PublicApiTest):
    def test_history_counts_each_reviewed_notice_once_per_kind(self):
        with archive.connect(self.path) as db:
            archive.publish_review(db, 'KEIS-9', self.version, 'test', True,
                [{'term': '한국사', 'kind': 'score', 'scope': '전체', 'document_id': 1, 'location': '표', 'quote': '한국사능력검정시험 2급 1급'},
                 {'term': '한국사', 'kind': 'score', 'scope': '전체', 'document_id': 1, 'location': '표', 'quote': '한국사능력검정시험 2급 1급'}],
                [])
        result = service.api_history('한국사')
        self.assertEqual(result['reviewed_notices'], 1)
        self.assertEqual(result['by_kind'], {'score': 1})

    def test_history_without_reviews_reports_zero_sample_not_statistics(self):
        self.assertEqual(service.api_history('한국사')['reviewed_notices'], 0)


class RevisionsTest(PublicApiTest):
    def test_unverified_revisions_are_hidden_and_verified_ones_are_shown(self):
        with archive.connect(self.path) as db:
            db.execute("""INSERT INTO revisions(notice_id,revision_date,target_field,old_value,new_value,attachment_diff_url,verified)
                VALUES('KEIS-10','2026-09-17','시험과목','경영학개론','회계학개론','u',0)""")
        self.assertEqual(service.api_get_revisions(), [])
        with archive.connect(self.path) as db:
            db.execute("UPDATE revisions SET verified=1")
        rows = service.api_get_revisions()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['new_value'], '회계학개론')


class ReviewerAuthTest(PublicApiTest):
    def setUp(self):
        super().setUp()
        import hashlib, json
        self.reviewers = Path(self.tmp.name) / 'reviewers.json'
        self.reviewers.write_text(json.dumps({
            'kim': hashlib.sha256(b'token-kim').hexdigest(),
            'lee': hashlib.sha256(b'token-lee').hexdigest()}), encoding='utf-8')
        self._old = service.REVIEWERS_FILE
        service.REVIEWERS_FILE = str(self.reviewers)

    def tearDown(self):
        service.REVIEWERS_FILE = self._old
        super().tearDown()

    def test_valid_token_returns_its_reviewer_id(self):
        self.assertEqual(service.require_reviewer('token-kim'), 'kim')
        self.assertEqual(service.require_reviewer('token-lee'), 'lee')

    def test_missing_or_wrong_token_is_rejected(self):
        from fastapi import HTTPException
        for bad in [None, '', 'token-x', 'token-kim ']:
            with self.assertRaises(HTTPException) as cm:
                service.require_reviewer(bad)
            self.assertEqual(cm.exception.status_code, 403)

    def test_plaintext_tokens_are_not_in_the_file(self):
        self.assertNotIn('token-kim', self.reviewers.read_text(encoding='utf-8'))

    def test_review_is_recorded_under_token_owner_not_form_field(self):
        with archive.connect(self.path) as db:
            doc_id = db.execute('SELECT id FROM source_documents WHERE version_id=?', (self.version,)).fetchone()[0]
        rid = None
        with archive.connect(self.path) as db:
            rid = archive.publish_review(db, 'KEIS-9', self.version, service.require_reviewer('token-lee'), True,
                [{'term': '한국사', 'kind': 'score', 'scope': 's', 'document_id': doc_id, 'location': 'l',
                  'quote': '한국사능력검정시험 2급 1급'}], [])
            row = db.execute('SELECT reviewer FROM notice_reviews WHERE id=?', (rid,)).fetchone()
        self.assertEqual(row['reviewer'], 'agent-assisted (lee)')


class StaleReviewTest(PublicApiTest):
    def _review_kim(self, version):
        with archive.connect(self.path) as db:
            did = db.execute('SELECT id FROM source_documents WHERE version_id=?', (version,)).fetchone()[0]
            archive.publish_review(db, 'KEIS-9', version, 'kim', True,
                [{'term': '한국사', 'kind': 'score', 'scope': 's', 'document_id': did, 'location': 'l',
                  'quote': '한국사능력검정시험 2급 1급'}],
                [{'group': '한국사', 'calculation_type': 'SAME_EXAM_HIGHEST', 'document_id': did,
                  'location': 'l', 'quote': '한국사능력검정시험 2급 1급',
                  'items': [{'name': '한국사 2급', 'score': 5}]}])

    def _change_source(self):
        job = dict(notice_id='KEIS-9', source_type='KEIS', institution='기관', title='공고 9',
                   posted_date='2026-01-01', deadline='2026-01-31', employment_type='정규직', region='서울',
                   original_url='https://www.keis.or.kr/keis/ko/bbs/236/detail.do?pstSn=9')
        doc = dict(url=job['original_url'], name='본문', media_type='text/html', error=None,
                   content=b'<p>changed</p>', text='한국사능력검정시험 2급 1급 개정')
        with archive.connect(self.path) as db:
            archive.save_notice(db, job, [doc])

    def test_reviewed_then_source_changed_becomes_stale_and_scores_are_blocked(self):
        self._review_kim(self.version)
        self.assertEqual(service.public_rules('KEIS-9')['status'], 'reviewed')
        self._change_source()
        self.assertEqual(service.public_rules('KEIS-9')['status'], 'stale')
        with self.assertRaises(ValueError):
            service.calculate_public('KEIS-9', {'selected': ['한국사 2급']})
        self.assertEqual(service.api_history('한국사')['reviewed_notices'], 0)

    def test_review_status_listing_shows_stale_for_reviewer_console(self):
        self._review_kim(self.version)
        self._change_source()
        with archive.connect(self.path) as db:
            self.assertEqual(archive.review_status(db, 'KEIS-9'), 'stale')
            self.assertEqual(archive.review_status(db, 'KEIS-10'), 'unreviewed')


class ChangedDocumentsTest(StaleReviewTest):
    def test_lists_only_attachments_that_changed_since_review(self):
        self._review_kim(self.version)
        self.assertEqual(service.api_review_notices.__name__, 'api_review_notices')
        with archive.connect(self.path) as db:
            self.assertEqual(archive.changed_documents(db, 'KEIS-9'), [])
        self._change_source()
        with archive.connect(self.path) as db:
            changes = archive.changed_documents(db, 'KEIS-9')
        self.assertEqual(changes, [{'name': '본문', 'change': 'changed'}])

    def test_added_attachment_is_reported_as_added(self):
        self._review_kim(self.version)
        job = dict(notice_id='KEIS-9', source_type='KEIS', institution='기관', title='공고 9',
                   posted_date='2026-01-01', deadline='2026-01-31', employment_type='정규직', region='서울',
                   original_url='https://www.keis.or.kr/keis/ko/bbs/236/detail.do?pstSn=9')
        docs = [dict(url=job['original_url'], name='본문', media_type='text/html', error=None,
                     content=b'<p>x</p>', text='한국사능력검정시험 2급 1급'),
                dict(url='https://x/new.pdf', name='새 별첨.pdf', media_type='application/pdf', error=None,
                     content=b'%PDF-new', text='추가 문서')]
        with archive.connect(self.path) as db:
            archive.save_notice(db, job, docs)
            self.assertIn({'name': '새 별첨.pdf', 'change': 'added'}, archive.changed_documents(db, 'KEIS-9'))

if __name__ == '__main__':
    unittest.main()
