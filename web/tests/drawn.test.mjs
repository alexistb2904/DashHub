import assert from "node:assert/strict";
import { isDrawn } from "../src/deck/drawn.ts";

const drawn = (index, near, ahead) => [0, 1, 2, 3, 4].filter((page) => isDrawn(page, index, near, ahead));

assert.deepEqual(drawn(2, null, -1), [2], "at rest, only the page on screen");
assert.deepEqual(drawn(2, null, 2), [1, 2, 3], "with its neighbours once the screen has settled on it");
assert.deepEqual(drawn(0, null, 0), [0, 1], "the first page has one neighbour");
assert.deepEqual(drawn(2, [1, 3], 2), [1, 2, 3], "a swipe that starts there draws nothing new");
assert.deepEqual(drawn(3, [2, 3], 2), [2, 3], "the page after next waits until the slide has ended");
assert.deepEqual(drawn(4, [0, 4], 0), [0, 1, 2, 3, 4], "a jump draws every page it passes");
assert.deepEqual(drawn(4, null, 0), [4], "and then forgets them");
