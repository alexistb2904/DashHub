package com.dashhub.companion

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Test
import java.io.File
import java.security.MessageDigest
import java.security.cert.CertificateFactory

class CompanionUpdatesTest {
    private val repo = "alexistb2904/DashHub"
    private val url = "https://github.com/$repo/releases/download/v0.4.0/DashHub-Companion.apk"
    private val sha = "a".repeat(64)
    private fun manifest(code: Int = 8, downloadUrl: String = url, hash: String = sha) =
        JSONObject().put("version", "0.4.0").put("android", JSONObject()
            .put("versionCode", code).put("versionName", "0.3.2").put("url", downloadUrl)
            .put("size", 3_000_000).put("sha256", hash))

    @Test fun desktopOnlyReleasesAndReusedApksDoNotTriggerUpdates() {
        assertNull(companionRelease(JSONObject().put("version", "0.4.0"), 7, repo))
        assertNull(companionRelease(manifest(), 8, repo))
        assertNull(companionRelease(manifest(), 9, repo))
    }

    @Test fun aNewerApkUsesItsOwnMetadata() {
        val release = requireNotNull(companionRelease(manifest(), 7, repo))
        assertEquals(8L, release.versionCode)
        assertEquals("0.3.2", release.versionName)
        assertEquals(url, release.url.toString())
        assertEquals(sha, release.sha256)
        assertEquals(3_000_000L, release.size)
    }

    @Test fun refusesUntrustedUrlsAndInvalidChecksums() {
        assertThrows(IllegalArgumentException::class.java) {
            companionRelease(manifest(downloadUrl = url.replace(repo, "another/DashHub")), 7, repo)
        }
        assertThrows(IllegalArgumentException::class.java) {
            companionRelease(manifest(hash = "invalid"), 7, repo)
        }
    }

    @Test fun theSiteIsAskedBeforeGitHubForTheOfficialRepositoryOnly() {
        val github = { name: String -> "https://github.com/$name/releases/latest/download/latest.json" }
        assertEquals(listOf("https://dashhub.alexistb.com/api/v1/latest.json", github(repo)), releaseFeeds(repo))
        assertEquals(listOf(github("another/DashHub")), releaseFeeds("another/DashHub"))
    }

    @Test fun bundledRootsAreTheExpectedCertificates() {
        val expected = mapOf(
            "isrg_root_x1" to "96bcec06264976f37460779acf28c5a7cfe8a3c0aae11a8ffcee05c0bddf08c6",
            "usertrust_ecc" to "4ff460d54b9c86dabfbcfc5712e0400d2bed3fbc4d4fbdaa86e06adcd2a9ad7a",
        )
        for ((name, sha256) in expected) {
            val cert = File("src/main/res/raw/$name.pem").inputStream().use { CertificateFactory.getInstance("X.509").generateCertificate(it) }
            assertEquals(name, sha256, MessageDigest.getInstance("SHA-256").digest(cert.encoded).joinToString("") { "%02x".format(it) })
        }
    }
}
