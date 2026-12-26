export type Status = "pending" | "changes" | "published" | "hidden" | "rejected";

export const STATUS: Record<Status, string> = {
	pending: "store.waiting_for_review",
	changes: "store.changes_requested",
	published: "store.published",
	hidden: "store.hidden",
	rejected: "store.refused",
};

export const LEVELS = { info: "store.information", warning: "store.warning", danger: "store.important" } as const;
export type Level = keyof typeof LEVELS;

/** What each audit action reads as: "<who> <verb> <target>". */
export const ACTIONS: Record<string, string> = {
	submit: "submitted",
	resubmit: "store.sent_back_for_review",
	edit: "store.edited_the_listing_of",
	approve: "published",
	changes: "store.asked_for_changes_on",
	reject: "refused",
	hide: "hid",
	unhide: "store.made_visible_again",
	message: "store.wrote_to_the_author_of",
	note: "store.left_an_internal_note_on",
	lock: "locked",
	unlock: "unlocked",
	block: "store.paused_downloads_of",
	unblock: "store.resumed_downloads_of",
	notice: "store.set_a_notice_on",
	"clear-notice": "store.removed_the_notice_from",
	sync: "store.checked_the_tags_of",
	delete: "deleted",
	role: "store.changed_the_role_of",
	verify: "verified",
	unverify: "store.removed_the_verified_badge_of",
	ban: "suspended",
	unban: "store.lifted_the_suspension_of",
	"sign-out": "store.signed_out",
	rename: "renamed",
	"delete-comment": "store.deleted_a_comment_by",
	error: "store.hit_a_server_error_while_saving",
};
