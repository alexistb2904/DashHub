import { fold } from "../../app/search.ts";

/* Words people use for the same thing, in the languages of the site. An underscore joins the words of an expression. */
const SAME = [
	"light lamp bulb led rgb lumiere lampe ampoule eclairage luz luces bombilla",
	"smart_home domotique domotica",
	"home maison casa hogar",
	"smart intelligent intelligente inteligente connecte connectee",
	"music song musique chanson musica cancion",
	"lyrics paroles letra",
	"sound audio son sonido",
	"voice voix voz",
	"mic microphone micro microfono",
	"mute muet silenciar",
	"headset headphone casque auriculares",
	"speaker enceinte altavoz",
	"keyboard clavier teclado",
	"mouse souris raton",
	"screen ecran pantalla",
	"camera webcam camara",
	"tv television tele televisor",
	"remote telecommande mando",
	"movie film pelicula",
	"series serie tv_show",
	"game jeu jeux juego",
	"racing race carrera",
	"counter_strike cs2 csgo",
	"league_of_legends lol",
	"pet mascotte mascota tamagotchi",
	"weather forecast meteo clima tiempo",
	"time temps tiempo",
	"timer countdown minuteur minuterie temporizador",
	"calendar agenda calendrier calendario",
	"task todo checklist tache tarea",
	"reminder alarm rappel alarme recordatorio alarma",
	"habit habitude habito",
	"mail email courriel correo",
	"message mensaje",
	"meeting video_call reunion visio visioconference videollamada",
	"slide presentation diapo diaporama diapositive diapositiva presentacion",
	"news headlines actualite actu noticia",
	"stock bourse bolsa",
	"crypto bitcoin btc ethereum",
	"price prix precio",
	"ai ia",
	"home_assistant hass",
	"wake_on_lan wol",
	"network reseau",
	"server serveur servidor",
	"container conteneur contenedor",
	"virtual_machine vm",
	"virtual virtuel virtuelle",
	"monitoring surveillance monitorizacion",
	"temperature temperatura",
	"sensor capteur",
	"fan ventilateur ventilador",
	"battery batterie bateria",
	"printer imprimante impresora",
	"download telechargement descarga",
	"record enregistrement enregistrer grabacion grabar",
	"wallpaper fond fondo",
	"clipboard portapapeles",
].map((line) => line.split(" "));

const synonyms = new Map<string, Set<string>>();
for (const group of SAME) for (const word of group) synonyms.set(word, new Set([...(synonyms.get(word) ?? []), ...group]));

export const SYNONYM_WORDS = [...synonyms.keys()].filter((word) => !word.includes("_"));

/* PostgreSQL drops the small English words by itself. */
const IGNORED = new Set(
	"dashhub extension extensions extensiones plugin plugins addon addons le la les l un une des du de d et ou pour avec sur mon ma mes au aux el los las una y o para con mi mis del en".split(
		" "
	)
);

/** The words of a search that count, the same however it was typed. The SQL function `search_text` folds the listings the same way. */
export function searchWords(q: string) {
	const words = [
		...new Set(
			fold(q)
				.replace(/\bto[ -]do(s?)\b/g, "todo$1")
				.replace(/\bpresse[ -]papiers?\b/g, "clipboard")
				.match(/[\p{L}\p{N}]+/gu)
		),
	];
	const kept = words.filter((word) => !IGNORED.has(word));
	return kept.length ? kept : words;
}

/** What `to_tsquery` reads: every word or one of its synonyms, or `any` of them. The last word may still be unfinished. */
export function tsquery(words: string[], any = false) {
	return words
		.map((word, i) => {
			const same = synonyms.get(word) ?? synonyms.get(word.replace(/s$/, "")) ?? [];
			const others = [...same].filter((other) => other !== word).map((other) => other.replaceAll("_", " <-> "));
			return `(${[i === words.length - 1 ? `${word}:*` : word, ...others].join(" | ")})`;
		})
		.join(any ? " | " : " & ");
}
