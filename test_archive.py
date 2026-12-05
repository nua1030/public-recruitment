import tempfile
import unittest
from pathlib import Path

import archive


class ArchiveTest(unittest.TestCase):
    def test_unchanged_source_reuses_snapshot_and_changes_keep_original(self):
        with tempfile.TemporaryDirectory() as directory:
            with archive.connect(Path(directory) / 'test.db') as db:
                job = dict(notice_id='KEIS-1', source_type='KEIS', institution='한국고용정보원',
                           title='채용공고', posted_date='2024-01-01', deadline=None,
                           employment_type=None, region=None, original_url='https://keis.or.kr/post')
                doc = dict(url=job['original_url'], name='본문', media_type='text/html', error=None,
                           content=b'<p>first</p>', text='first')
                first = archive.save_notice(db, job, [doc])
                self.assertEqual(archive.save_notice(db, job, [doc]), first)
                doc.update(content=b'<p>second</p>', text='second')
                second = archive.save_notice(db, job, [doc])
                self.assertNotEqual(second, first)
                snapshots = db.execute('SELECT content FROM source_documents ORDER BY id').fetchall()
                self.assertEqual([row['content'] for row in snapshots], [b'<p>first</p>', b'<p>second</p>'])

    def test_review_rejects_unmatched_evidence_and_expires_after_change(self):
        with tempfile.TemporaryDirectory() as directory, archive.connect(Path(directory) / 'test.db') as db:
            job = dict(notice_id='KEIS-1', source_type='KEIS', institution='기관', title='공고',
                       posted_date='2024-01-01', original_url='https://keis.or.kr/post')
            doc = dict(url=job['original_url'], name='본문', media_type='text/html', error=None,
                       content=b'first', text='한국사능력검정시험 2급 이상')
            version = archive.save_notice(db, job, [doc])
            condition = dict(term='한국사', category='eligibility', scope='일반',
                             document_id=1, location='응시자격', quote='없는 문장')
            with self.assertRaisesRegex(ValueError, '인용'):
                archive.publish_review(db, 'KEIS-1', version, 'test', True, [condition], [])
            condition['quote'] = doc['text']
            archive.publish_review(db, 'KEIS-1', version, 'test', True, [condition], [])
            self.assertEqual(archive.get_review(db, 'KEIS-1')['conditions'][0]['term'], '한국사')
            doc.update(content=b'changed', text='다른 조건')
            archive.save_notice(db, job, [doc])
            self.assertIsNone(archive.get_review(db, 'KEIS-1'))
            with self.assertRaisesRegex(ValueError, '버전'):
                archive.publish_review(db, 'KEIS-1', version, 'test', True, [condition], [])
