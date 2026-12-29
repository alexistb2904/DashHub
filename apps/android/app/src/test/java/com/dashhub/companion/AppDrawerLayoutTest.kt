package com.dashhub.companion

import org.junit.Assert.*
import org.junit.Test

class AppDrawerLayoutTest {
    private val installed = listOf("a/Camera", "b/Chrome", "c/Maps", "d/Music", "e/Photos")

    private fun model(layout: DrawerLayout = DrawerLayout()) = AppDrawerModel(installed, layout)

    @Test
    fun startsAlphabeticalWithNothingPinned() {
        val drawer = model()
        assertEquals(installed, drawer.items)
        assertTrue(drawer.pinned.isEmpty() && drawer.folders.isEmpty())
    }

    @Test
    fun pinnedAppsLeaveTheListAndComeBackInPlace() {
        val pinned = model(model().pin("d/Music"))
        assertEquals(listOf("d/Music"), pinned.pinned)
        assertFalse("d/Music" in pinned.items)
        val back = model(pinned.unpin("d/Music"))
        assertEquals(installed, back.items)
        assertTrue(back.layout.order.isEmpty())
    }

    @Test
    fun reorderingKeepsTheOrderAndNewAppsGoLast() {
        val moved = model().moveItem(4, 0)
        assertEquals(listOf("e/Photos", "a/Camera", "b/Chrome", "c/Maps", "d/Music"), model(moved).items)
        val later = AppDrawerModel(installed + "f/Zoom", moved)
        assertEquals("f/Zoom", later.items.last())
        assertEquals("e/Photos", later.items.first())
    }

    @Test
    fun pinsCanBeReordered() {
        val two = model(model(model().pin("a/Camera")).pin("e/Photos"))
        assertEquals(listOf("e/Photos", "a/Camera"), model(two.movePinned(1, 0)).pinned)
    }

    @Test
    fun aFolderTakesTheAppsPlaceAndGathersOthers() {
        val created = model(model().createFolder("b/Chrome", "web", "  Web   tools "))
        assertEquals(listOf("a/Camera", "folder:web", "c/Maps", "d/Music", "e/Photos"), created.items)
        assertEquals("Web tools", created.folders["web"]!!.name)
        val grown = model(created.addToFolder("c/Maps", "web"))
        assertEquals(listOf("b/Chrome", "c/Maps"), grown.folders["web"]!!.apps)
        assertEquals(listOf("a/Camera", "folder:web", "d/Music", "e/Photos"), grown.items)
        assertEquals(listOf("c/Maps", "b/Chrome"), model(grown.moveInFolder("web", 1, 0)).folders["web"]!!.apps)
    }

    @Test
    fun anAppLivesInOnePlaceOnly() {
        val foldered = model(model(model().createFolder("b/Chrome", "web", "Web")).addToFolder("c/Maps", "web"))
        val pinned = model(foldered.pin("c/Maps"))
        assertEquals(listOf("b/Chrome"), pinned.folders["web"]!!.apps)
        assertEquals(listOf("c/Maps"), pinned.pinned)
        val refiled = model(pinned.addToFolder("c/Maps", "web"))
        assertTrue(refiled.pinned.isEmpty())
        assertEquals(listOf("b/Chrome", "c/Maps"), refiled.folders["web"]!!.apps)
    }

    @Test
    fun removingTheLastAppDissolvesTheFolder() {
        val created = model(model().createFolder("b/Chrome", "web", "Web"))
        val two = model(created.addToFolder("d/Music", "web"))
        val one = model(two.removeFromFolder("d/Music"))
        assertEquals(listOf("a/Camera", "folder:web", "d/Music", "c/Maps", "e/Photos"), one.items)
        val none = model(one.removeFromFolder("b/Chrome"))
        assertTrue(none.layout.folders.isEmpty())
        assertEquals(listOf("a/Camera", "b/Chrome", "d/Music", "c/Maps", "e/Photos"), none.items)
    }

    @Test
    fun ungroupingPutsTheAppsWhereTheFolderWas() {
        val created = model(model(model().createFolder("d/Music", "fun", "Fun")).addToFolder("a/Camera", "fun"))
        val flat = model(created.ungroup("fun"))
        assertTrue(flat.layout.folders.isEmpty())
        assertEquals(listOf("b/Chrome", "c/Maps", "d/Music", "a/Camera", "e/Photos"), flat.items)
    }

    @Test
    fun renamesOnlyToARealName() {
        val created = model().createFolder("a/Camera", "f1", "Photo")
        assertEquals(created, model(created).renameFolder("f1", "   "))
        assertEquals("Snaps", model(model(created).renameFolder("f1", "Snaps")).folders["f1"]!!.name)
        assertEquals(DrawerLayout.MAX_NAME, DrawerLayout.cleanName("x".repeat(90))!!.length)
    }

    @Test
    fun uninstalledAppsAreHiddenButKept() {
        val layout = model(model().pin("e/Photos")).createFolder("a/Camera", "f1", "Photo")
        val without = AppDrawerModel(listOf("a/Camera", "b/Chrome"), layout)
        assertTrue(without.pinned.isEmpty())
        assertEquals(listOf("folder:f1", "b/Chrome"), without.items)
        assertEquals(listOf("e/Photos"), model(without.moveItem(0, 1)).pinned)
    }

    @Test
    fun survivesAStorageRoundTripAndRejectsJunk() {
        val layout = model(model(model().pin("e/Photos")).createFolder("a/Camera", "f1", "Photo")).moveItem(0, 2)
        assertEquals(layout, DrawerLayout.fromJson(layout.toJson().toString()))
        assertEquals(DrawerLayout(), DrawerLayout.fromJson("not json"))
        assertEquals(DrawerLayout(), DrawerLayout.fromJson(null))
        val junk = DrawerLayout.fromJson("""{"pinned":["x", "a/Camera", "a/Camera"],"folders":[{"id":"../x","name":"A","apps":[]},{"id":"ok","name":"  ","apps":[]}]}""")
        assertEquals(listOf("a/Camera"), junk.pinned)
        assertTrue(junk.folders.isEmpty())
    }

    @Test
    fun movesStayInBounds() {
        assertEquals(listOf(1, 2, 3), AppDrawerModel.move(listOf(1, 2, 3), 0, 5))
        assertEquals(listOf(2, 3, 1), AppDrawerModel.move(listOf(1, 2, 3), 0, 2))
    }

    @Test
    fun anAppThatIsHiddenForNowKeepsItsPlaceInTheOrder() {
        val moved = model().moveItem(3, 1)
        val without = AppDrawerModel(installed - "d/Music", moved)
        val changed = without.pin("c/Maps")
        assertEquals(listOf("a/Camera", "d/Music", "b/Chrome", "e/Photos"), model(changed).items)
    }
}
