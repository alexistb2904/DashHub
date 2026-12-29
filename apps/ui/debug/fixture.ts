export type Fixture = {
	state: Record<string, unknown>;
	long?: Record<string, unknown>;
	empty?: Record<string, unknown>;
	routes?: Record<string, unknown>;
	widgets?: Record<string, Record<string, unknown>>;
};

export type MakeFixture = (T: number) => Fixture;
