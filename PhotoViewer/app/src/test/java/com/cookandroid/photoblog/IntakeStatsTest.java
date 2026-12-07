package com.cookandroid.photoblog;

import org.json.JSONObject;
import org.junit.Test;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

// FinalTerm 자유기능 F3(Client) - Android 로컬 JUnit 테스트 (app/src/test, 안드로이드 프레임워크 불필요)
// ApiClient의 순수 함수(intakeStatsUrl / parseIntakeStats / formatIntakeSummary)만 떼어내어 검증한다.
public class IntakeStatsTest {

    @Test
    public void intakeStatsUrl_normalizesTrailingSlash() {
        assertEquals("http://10.0.2.2:8000/api_root/intake-today/",
                ApiClient.intakeStatsUrl("http://10.0.2.2:8000"));
        assertEquals("http://10.0.2.2:8000/api_root/intake-today/",
                ApiClient.intakeStatsUrl("http://10.0.2.2:8000/"));
    }

    @Test
    public void parseIntakeStats_readsAllFields() throws Exception {
        JSONObject json = new JSONObject();
        json.put("date", "2026-12-07");
        json.put("count", 3);
        json.put("last_intake_at", "2026-12-07T10:20:00+09:00");
        json.put("last_drink_type", "cup");
        json.put("warn_threshold", 4);
        json.put("warn", false);

        ApiClient.IntakeStats stats = ApiClient.parseIntakeStats(json);
        assertEquals(3, stats.count);
        assertFalse(stats.warn);
        assertEquals(4, stats.warnThreshold);
        assertEquals("cup", stats.lastDrinkType);
        assertEquals("2026-12-07T10:20:00+09:00", stats.lastIntakeAt);
    }

    @Test
    public void parseIntakeStats_handlesNullLastIntake() throws Exception {
        JSONObject json = new JSONObject();
        json.put("count", 0);
        json.put("warn", false);
        json.put("warn_threshold", 4);
        json.put("last_intake_at", JSONObject.NULL);
        json.put("last_drink_type", JSONObject.NULL);

        ApiClient.IntakeStats stats = ApiClient.parseIntakeStats(json);
        assertEquals(0, stats.count);
        assertEquals(null, stats.lastIntakeAt);
        assertEquals(null, stats.lastDrinkType);
    }

    @Test
    public void formatIntakeSummary_zeroCount_showsNoRecordMessage() {
        ApiClient.IntakeStats stats = new ApiClient.IntakeStats();
        stats.count = 0;
        stats.warn = false;
        String msg = ApiClient.formatIntakeSummary(stats);
        assertTrue(msg.contains("없어요"));
    }

    @Test
    public void formatIntakeSummary_belowThreshold_showsPlainCount() {
        ApiClient.IntakeStats stats = new ApiClient.IntakeStats();
        stats.count = 2;
        stats.warn = false;
        String msg = ApiClient.formatIntakeSummary(stats);
        assertTrue(msg.contains("2잔째"));
        assertFalse(msg.contains("쉬어가는"));
    }

    @Test
    public void formatIntakeSummary_warnTrue_showsWarningMessage() {
        ApiClient.IntakeStats stats = new ApiClient.IntakeStats();
        stats.count = 5;
        stats.warn = true;
        String msg = ApiClient.formatIntakeSummary(stats);
        assertTrue(msg.contains("5잔째"));
        assertTrue(msg.contains("쉬어가는"));
    }
}
