import contextlib
import datetime as dt
import io
import json
import os
import tempfile
import threading
import time
import unittest
from unittest import mock
import sportsdb
from sportsdb import parse_listings, parse_event, merge_events


class SportsDBTests(unittest.TestCase):
    now = dt.datetime(2026,11,7,12,tzinfo=dt.timezone.utc)

    def page(self, time='23:30', day='7th November'):
        return f'''<h2>Sports On TV today: Saturday {day}</h2><td class="tv-event-card">
        <a href="/event/123-full-event-name">Truncated event</a> {time} UTC
        <a href="/channel/1-sky-sport-uno"></a>Sky Sport Uno<br>
        <a href="/channel/2-tv8">TV8</a><br></td><footer>Timezone: UTC</footer>'''

    def test_utc_date_rollover_and_all_broadcasters(self):
        row = parse_listings(self.page(),self.now)[0]
        self.assertEqual(row['date'],dt.date(2026,11,8))
        self.assertEqual(row['time'],'00:30')
        self.assertEqual(row['channels'],'Sky Sport Uno, TV8')

    def test_dst_summer(self):
        now=dt.datetime(2026,7,7,12,tzinfo=dt.timezone.utc)
        row=parse_listings(self.page('22:30','7th July'),now)[0]
        self.assertEqual((row['date'],row['time']),(dt.date(2026,7,8),'00:30'))

    def test_missing_stale_and_timezone_changed_fail(self):
        for raw in ['',self.page(day='6th November'),self.page().replace('Timezone: UTC','Timezone: CET'),
                    self.page().replace('Timezone: UTC','Timezone: UTC+01:00'),
                    self.page().replace('Timezone: UTC','Timezone: UTC +01:00'),
                    self.page().replace('Timezone: UTC','Timezone: UTC−01:00'),
                    self.page().replace('Timezone: UTC','Timezone: UTCX')]:
            with self.assertRaises(ValueError):
                parse_listings(raw,self.now)

    def empty_page(self, body):
        return f'''<h2>Sports On TV today: Saturday 7th November</h2>
        <table class='tv-events-grid'><tr>{body}</tr></table><footer>Timezone: UTC</footer>'''

    def test_empty_day_returns_no_rows(self):
        raw=self.empty_page('No TV events found for today...<br>Why not add some?')
        self.assertEqual(parse_listings(raw,self.now),[])

    def test_no_cards_without_empty_marker_fails(self):
        with self.assertRaises(ValueError):
            parse_listings(self.empty_page(''),self.now)

    def test_empty_marker_outside_listings_table_fails(self):
        raw=('<h2>Sports On TV today: Saturday 7th November</h2>'
             '<p>No TV events found for today</p><footer>Timezone: UTC</footer>')
        with self.assertRaises(ValueError):
            parse_listings(raw,self.now)

    def test_empty_marker_does_not_hide_cards(self):
        raw=self.page().replace('</footer>','</footer><table class="tv-events-grid"><tr>No TV events found for today</tr></table>')
        self.assertEqual(len(parse_listings(raw,self.now)),1)

    def test_empty_marker_with_renamed_event_row_fails(self):
        raw=self.empty_page('No TV events found for today</tr><tr class="tv-event-row">'
                            '<a href="/event/9-x">X</a> 12:00 UTC <a href="/channel/1-a">A</a>')
        with self.assertRaises(ValueError):
            parse_listings(raw,self.now)

    def test_live_style_footer_is_utc(self):
        raw=self.empty_page('No TV events found for today').replace(
            '<footer>Timezone: UTC</footer>',
            '<footer><span>Timezone:</span> <span style="text-transform:uppercase;">utc</span> <a>About</a></footer>')
        self.assertEqual(parse_listings(raw,self.now),[])

    def test_fetch_has_wall_clock_deadline(self):
        class Drip:
            def __enter__(self): return self
            def __exit__(self,*a): return False
            def read1(self,n):
                time.sleep(0.02)
                return b'x'
        with mock.patch.object(sportsdb.urllib.request,'urlopen',return_value=Drip()), \
             mock.patch.object(sportsdb,'FETCH_DEADLINE',0.1):
            with self.assertRaises(TimeoutError):
                sportsdb.fetch_html(sportsdb.URL)

    def run_in_tmp(self, side_effect=None, return_value=None):
        cwd=os.getcwd()
        out=io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                with mock.patch.object(sportsdb,'fetch_events',side_effect=side_effect,return_value=return_value), \
                     contextlib.redirect_stdout(out):
                    rows=sportsdb.load_events()
                status=json.loads(sportsdb.STATUS.read_text(encoding='utf-8'))
            finally:
                os.chdir(cwd)
        return rows,status,out.getvalue()

    def test_source_failure_is_skipped_and_recorded(self):
        rows,status,out=self.run_in_tmp(side_effect=ValueError('boom 50%'))
        self.assertEqual(rows,[])
        self.assertEqual((status['status'],status['events'],status['error']),('error',0,'ValueError: boom 50%'))
        self.assertEqual(out,'::warning title=TheSportsDB skipped::ValueError: boom 50%25\n')

    def test_empty_and_ok_status(self):
        rows,status,out=self.run_in_tmp(return_value=[])
        self.assertEqual((rows,status['status'],status['events'],out),([],'empty',0,''))
        rows,status,out=self.run_in_tmp(return_value=[{'title':'x'}])
        self.assertEqual((len(rows),status['status'],status['events'],out),(1,'ok',1,''))

    def test_status_write_failure_propagates(self):
        with mock.patch.object(sportsdb,'fetch_events',return_value=[]), \
             mock.patch.object(sportsdb,'write_status',side_effect=OSError('disk')):
            with self.assertRaises(OSError):
                sportsdb.load_events()

    def test_event_pages_have_overall_deadline(self):
        listing=[{'date':dt.date(2026,11,7),'time':'12:00','url':f'https://www.thesportsdb.com/event/{i}','channels':'X'} for i in range(8)]
        release=threading.Event()
        started=[]
        def blocked(url):
            if url==sportsdb.URL:
                return ''
            started.append(url)
            release.wait(5)
            return ''
        try:
            with mock.patch.object(sportsdb,'parse_listings',return_value=listing), \
                 mock.patch.object(sportsdb,'fetch_html',side_effect=blocked), \
                 mock.patch.object(sportsdb,'DETAILS_BUDGET',0.1):
                with self.assertRaises(TimeoutError):
                    sportsdb.fetch_events()
        finally:
            release.set()
        time.sleep(0.1)
        # Four workers ran; the queued pages were cancelled, not fetched after the deadline.
        self.assertEqual(len(started),4)

    def test_full_name_from_structured_event(self):
        raw='''<a href="/sport/basketball">Basketball</a>
        <script type="application/ld+json">{"@type":"SportsEvent","name":"Dallas Mavericks vs Utah Jazz", "organizer":{"name":"NBA"}}</script>'''
        row=parse_event(raw)
        self.assertEqual(row['title'],'Dallas Mavericks-Utah Jazz')
        self.assertEqual((row['sport'],row['competition']),('Basket','NBA'))

    def test_merge_translated_fixtures_keep_all_channels(self):
        date=dt.date(2026,11,7)
        row={'time':'12:40','sport':'Rugby','competition':'Nations Championship',
             'title':'Italia-Sudafrica','channels':'Sky Sport Arena'}
        other={'date':date,'time':'12:40','sport':'Rugby','competition':'Rugby',
               'title':'Italy Rugby-South Africa Rugby','channels':'Sky Sport Uno, TV8',
               'sources':['TheSportsDB']}
        merged=merge_events([(date,[row])],[other])
        self.assertEqual(len(merged[0][1]),1)
        self.assertEqual(merged[0][1][0]['sources'],['Virgilio','TheSportsDB'])
        self.assertEqual(merged[0][1][0]['channels'],'Sky Sport Arena, Sky Sport Uno, TV8')

    def test_gender_and_time_remain_distinct(self):
        date=dt.date(2026,11,7)
        row={'time':'15:00','sport':'Calcio','competition':'Serie A','title':'Milan-Inter','channels':'Sky'}
        woman={**row,'date':date,'sport':'Calcio femminile','title':'AC Milan Women-Inter Milano Women','sources':['TheSportsDB']}
        replay={**row,'date':date,'time':'18:00','sources':['TheSportsDB']}
        self.assertEqual(len(merge_events([(date,[row])],[woman,replay])[0][1]),3)
        original={**row,'sport':'Calcio femminile'}
        self.assertEqual(len(merge_events([(date,[original])],[woman])[0][1]),1)


if __name__=='__main__':
    unittest.main()
