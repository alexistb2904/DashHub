import type { MakeFixture } from "../fixture";
const chart = (T: number, base: number, amp: number) =>
	Array.from({ length: 25 }, (_, i) => ({
		time: new Date((T - 3600 * (24 - i)) * 1000).toISOString().slice(11, 16),
		price: base + Math.sin(i / 3) * amp + i * (amp / 20),
	}));
const asset = (T: number, kind: string, id: string, name: string, symbol: string, price: number, change: number, currency: string) => ({
	value: `${kind}:${id}`,
	kind,
	name,
	symbol,
	price,
	change,
	currency,
	chart: chart(T, price, price * 0.02),
	updated: T - 30,
});
const make: MakeFixture = (T) => ({
	state: {
		markets: {
			currency: "usd",
			stocks_need_key: false,
			problem: null,
			assets: {
				crypto_bitcoin: asset(T, "crypto", "bitcoin", "Bitcoin", "BTC", 67250.5, 2.35, "USD"),
				crypto_ethereum: asset(T, "crypto", "ethereum", "Ethereum", "ETH", 3480.12, -1.2, "USD"),
				crypto_dogecoin: asset(T, "crypto", "dogecoin", "Dogecoin", "DOGE", 0.162345, 5.4, "USD"),
				stock_AAPL: asset(T, "stock", "AAPL", "Apple Inc", "AAPL", 231.4, 0.8, "USD"),
			},
		},
	},
	long: {
		markets: {
			currency: "usd",
			stocks_need_key: false,
			problem: null,
			assets: Object.fromEntries(
				Array.from({ length: 30 }, (_, i) => [
					`crypto_coin-${i}`,
					asset(
						T,
						"crypto",
						`coin-${i}`,
						`Extremely long coin name number ${i} Supercalifragilisticexpialidocious Token`,
						`LONGSYMBOL${i}`,
						98765432.1 + i * 1000,
						i % 2 ? -12.34 : 56.78,
						"USD"
					),
				])
			),
		},
	},
	empty: {
		markets: { currency: "usd", stocks_need_key: true, problem: "The data source is slow to answer, trying again soon", assets: {} },
	},
	routes: {
		"/p/markets/search": [
			{ value: "crypto:bitcoin", label: "Bitcoin (BTC)", icon: "coin", group: "Crypto" },
			{ value: "stock:AAPL", label: "Apple Inc (AAPL · NASDAQ)", icon: "chart", group: "Stocks" },
		],
	},
	widgets: {
		"markets.watch": {
			assets: [
				{ value: "crypto:bitcoin", label: "Bitcoin (BTC)" },
				{ value: "crypto:ethereum", label: "Ethereum (ETH)" },
				{ value: "crypto:dogecoin", label: "Dogecoin (DOGE)" },
				{ value: "stock:AAPL", label: "Apple Inc (AAPL)" },
			],
		},
	},
});
export default make;
