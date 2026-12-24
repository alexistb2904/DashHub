import type { MakeFixture } from "../fixture";
const make: MakeFixture = (T) => ({
	state: {
		mail: {
			unread: 31,
			has_unread: true,
			errors: 0,
			checked: T - 60,
			accounts: [
				{
					n: 1,
					label: "Gmail",
					ok: true,
					unread: 12,
					error: null,
					folders: [
						{ name: "INBOX", unread: 9, total: 480, error: null },
						{ name: "Work", unread: 3, total: 120, error: null },
					],
				},
				{ n: 2, label: "Fastmail", ok: true, unread: 19, error: null, folders: [{ name: "INBOX", unread: 19, total: 2210, error: null }] },
				{ n: 3, label: "Outlook", ok: true, unread: 0, error: null, folders: [{ name: "INBOX", unread: 0, total: 35, error: null }] },
			],
		},
	},
	long: {
		mail: {
			unread: 123456,
			has_unread: true,
			errors: 1,
			checked: T - 60,
			accounts: Array.from({ length: 3 }, (_, i) => ({
				n: i + 1,
				label: `Very long account label number ${i + 1} for the stress test of the mail widget Supercalifragilisticexpialidocious`,
				ok: i !== 2,
				unread: i !== 2 ? 40000 + i * 1234 : null,
				error: i === 2 ? "The server refused the user name or the password, check them in the settings" : null,
				folders: Array.from({ length: 30 }, (_, j) => ({
					name: `Folder with a long name ${j + 1} Supercalifragilisticexpialidocious`,
					unread: j * 37,
					total: j * 400,
					error: null,
				})),
			})),
		},
	},
	empty: {
		mail: {
			unread: null,
			has_unread: false,
			errors: 1,
			checked: T - 60,
			accounts: [{ n: 1, label: "Gmail", ok: false, unread: null, error: "The server refused the user name or the password", folders: [] }],
		},
	},
	routes: {},
	widgets: { "mail.unread": { account: "all", breakdown: true } },
});
export default make;
