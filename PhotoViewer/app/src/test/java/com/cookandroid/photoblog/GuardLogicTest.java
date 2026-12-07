package com.cookandroid.photoblog;

import org.junit.Test;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

// FinalTerm 자유기능(Client) - "내 자리 지킴이" 관련 순수 함수 단위 테스트.
// ApiClient.parseIsoToMillis()만 떼어내어 검증 (지키기 종료 시 '도난 의심' 게시글이
// 지키기 시작 시각 이후인지 비교하는 데 사용되는 핵심 함수).
public class GuardLogicTest {

    @Test
    public void parseIsoToMillis_parsesOffsetDateTime() {
        long millis = ApiClient.parseIsoToMillis("2026-12-07T16:26:14.512488+09:00");
        assertTrue("파싱된 millis 값은 0보다 커야 함", millis > 0);
    }

    @Test
    public void parseIsoToMillis_laterTimestampIsGreater() {
        long earlier = ApiClient.parseIsoToMillis("2026-12-07T10:00:00+09:00");
        long later = ApiClient.parseIsoToMillis("2026-12-07T10:00:05+09:00");
        assertTrue("5초 뒤 시각이 더 큰 millis 값을 가져야 함", later > earlier);
        assertEquals(5000L, later - earlier);
    }

    @Test
    public void parseIsoToMillis_invalidString_returnsNegativeOne() {
        assertEquals(-1L, ApiClient.parseIsoToMillis("이건 날짜가 아님"));
    }

    @Test
    public void parseIsoToMillis_differentTimezoneOffsetsNormalizeToSameInstant() {
        // +09:00과 UTC(Z)는 같은 절대 시각이면 같은 millis 값을 가져야 함
        long kst = ApiClient.parseIsoToMillis("2026-12-07T19:00:00+09:00");
        long utc = ApiClient.parseIsoToMillis("2026-12-07T10:00:00Z");
        assertEquals(kst, utc);
    }
}
