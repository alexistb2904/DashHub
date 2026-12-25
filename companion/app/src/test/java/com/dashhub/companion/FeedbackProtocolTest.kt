package com.dashhub.companion

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test

class FeedbackProtocolTest {
    private val now = 1_800_000_000_000L
    private val token = "A".repeat(43)
    private val ticket = FeedbackProtocol.Ticket(12, token, "How can I dim it?", now, 0)
    private fun summary() = JSONObject().put("id", 12).put("count", 1).put("status", "already_available")
    private fun recent() = JSONObject().put("id", ticket.id).put("token", token).put("sent", now).put("text", ticket.text)

    @Test fun installationKeepsOnlyValidUnexpiredReceipts() {
        val records = JSONArray().put(recent())
            .put(recent().put("id", 13).put("sent", now - FeedbackProtocol.RETENTION - 1))
            .put(recent().put("id", 14).put("token", "bad"))
        assertEquals(listOf(ticket), FeedbackProtocol.local(records, now))
    }

    @Test fun aReplyIsUnreadUntilTheLocalCounterAdvances() {
        val data = JSONObject().put("tickets", JSONArray().put(summary()).put(JSONObject().put("id", 66).put("count", 1)))
        assertTrue(FeedbackProtocol.summaries(listOf(ticket), data).single().unread)
        assertFalse(FeedbackProtocol.summaries(listOf(ticket.copy(seen = 1)), data).single().unread)
        assertTrue(FeedbackProtocol.summaries(listOf(ticket.copy(id = 41)), data).isEmpty())
    }

    @Test fun aConversationKeepsBothSidesAndItsState() {
        val replies = JSONArray().put(JSONObject().put("text", "Open settings"))
            .put(JSONObject().put("text", "Which one?").put("mine", true))
        val open = summary().put("status", "open").put("open", true)
        val data = JSONObject().put("tickets", JSONArray().put(open)).put("replies", replies)
        val thread = FeedbackProtocol.thread(ticket, data)!!
        assertEquals(listOf(false, true), thread.replies.map { it.mine })
        assertTrue(thread.open && thread.waiting)
        assertFalse(FeedbackProtocol.summaries(listOf(ticket), JSONObject().put("tickets", JSONArray().put(summary()))).single().open)
    }

    @Test fun onlySafeLinksAndInlineWebpAreOffered() {
        val reply = JSONObject().put("text", "Use https://dashhub.alexistb.com/docs/android.")
            .put("links", JSONArray(listOf("javascript:alert(1)", "https://info:pass@example.com/", "https://example.com/help")))
            .put("images", JSONArray(listOf("https://example.com/tracking.png", "UklGRml4dHVyZQ==")))
        val data = JSONObject().put("tickets", JSONArray().put(summary())).put("replies", JSONArray().put(reply))
        val thread = FeedbackProtocol.thread(ticket, data)!!
        assertTrue(thread.available)
        assertEquals(listOf("https://example.com/help", "https://dashhub.alexistb.com/docs/android"), thread.replies.single().links)
        assertEquals(listOf("UklGRml4dHVyZQ=="), thread.replies.single().images)
        assertNull(FeedbackProtocol.thread(ticket.copy(id = 16), data))
    }
}
