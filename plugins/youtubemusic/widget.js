const { html, live: state, registerWidget, t, locale } = window.DashHub;
const { Gate, Art, Hint } = window.DashHub.music.app({ id: "youtubemusic", name: "YouTube Music", owns: (app) => /youtube[ -]?music|ytmdesktop/.test(app) });

const count = (n) => new Intl.NumberFormat(locale(), { notation: "compact", maximumSignificantDigits: 3 }).format(n);
const day = (text) => {
  const at = new Date(text);
  return Number.isNaN(at.getTime()) ? null : at.toLocaleDateString(locale(), { year: "numeric", month: "long", day: "numeric" });
};

function Song() {
  const s = state.value.youtubemusic ?? {};
  if (!s.track) return html`<${Hint} about="nothing" />`;
  if (s.views == null) return html`<${Hint} about="yt_pear" />`;
  const facts = [
    ["plays", count(s.views)],
    ["album", s.album],
    ["published", s.published && day(s.published)],
  ].filter(([, value]) => value);
  return html`<div class="mu-tile mu-about">
		<div class="mu-hero"><${Art} item=${{ type: "track", art: s.art }} size=${96} /><div class="mu-text"><h3>${s.track}</h3><p class="mu-s">${s.artist}</p></div></div>
		<dl class="mu-facts">${facts.map(([key, value]) => html`<div key=${key}><dt>${t(`youtubemusic.${key}`)}</dt><dd>${value}</dd></div>`)}</dl>
	</div>`;
}

registerWidget("youtubemusic.about", ({ w }) => html`<${Gate} w=${w}><${Song} /><//>`);
