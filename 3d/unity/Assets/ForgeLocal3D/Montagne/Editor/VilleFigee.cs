using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Forge.Interface.Editor;
using Forge.Pont;

namespace Forge.Montagne
{
    // Chambéry telle que le vrai service la rend (`jeu/sim/tests/` prouve que ces réponses sont les siennes), relue par les clients et donnée aux pages de la ville : la galerie les photographie,
    // les tests les jugent, sans service ni décor. Le site est celui du dépôt.
    public static class VilleFigee
    {
        const string DOSSIER = "Assets/ForgeLocal3D/Pont/Tests/", CHANTIERS = "cite-chambery-devis"; const int COTE_DU_TERRAIN = 400; const long PASSANT = 1;
        static T Lu<T>(Lecture<T> l) where T : class => l.Presente ? l.Donnees : throw new InvalidOperationException(l.Absence);
        static string Texte(string fichier) => File.ReadAllText(DOSSIER + fichier + ".json");

        public static CiteLue Cite() => Lu(ClientCite.Relire(Texte("cite-chambery"))); public static MetiersLus Metiers() => Lu(ClientMetiers.Relire(Texte("metiers-chambery"))); public static LivreLu Livre() => Lu(ClientLivre.Relire(Texte("livre-chambery"))); public static QuartiersLus Plan() => Lu(ClientQuartiers.Relire(Texte("quartiers-chambery")));
        // Un devis figé, par son cas : « accepte », « atelier », « amenagement », « ouvrage », « puits », « ruine », « sans_grain », « sans_place »…
        public static DevisDeChantier Devis(string cas) => Lu(ClientCite.RelireUnDevis(PartieFigee.Ecrire(PartieFigee.Document(CHANTIERS)[cas]))); public static IEnumerable<string> Cas => PartieFigee.Document(CHANTIERS).Keys;

        // Le site du dépôt, et ce que le service y ajoute : le terrain jugé et le premier jour.
        public static SiteLu Site()
        {
            string donnee = File.ReadAllText(Path.Combine(Path.GetFullPath("../.."), "jeu/data/sites/chambery.json")).TrimEnd(), rangees = string.Join(",", Enumerable.Repeat("\"" + new string('1', COTE_DU_TERRAIN) + "\"", COTE_DU_TERRAIN));
            return Lu(ClientSite.Relire(donnee.Substring(0, donnee.Length - 1) + ",\"terrain\":{\"coin\":[-1000,-1000],\"pas\":5,\"lignes\":[" + rangees + "]},\"premier_jour\":{\"foyers\":2185,\"parties\":[\"village\",\"enceinte\",\"forteresse\"],\"forteresse\":1,\"enceinte\":1,\"a_batir_m2\":341200,\"libre_m2\":187400,\"libre_dans_les_murs_m2\":21600}}"));
        }

        // L'état de l'écran, tout servi. Ce que le décor lui dirait vient des mêmes réponses : les maisons des logis, moins celles qui ont brûlé, les foyers des ateliers ; dehors, un seul foyer.
        public static EtatDeLaVille Etat()
        {
            var cite = Cite(); var metiers = Metiers(); var site = Site(); var debout = metiers.Logis.Where(l => !cite.Ruines.Exists(r => r.Lot == l.Lot)).ToDictionary(l => l.Lot, l => site.Lots[l.Lot].Avec(l.Usage, l.Niveau, site.Lots[l.Lot].Etages)); var forge = metiers.Ateliers.FindIndex(a => a.Usage == "forge" && a.Ouvert && a.Lot >= 0);
            var passant = new Personne { lot = metiers.Ateliers[forge].Lot, foyer = 0, membre = 0, metier = metiers.Ateliers[forge].Metier, role = "homme", atelier = forge, ouvrage = forge }; var femme = new Personne { lot = passant.lot, foyer = 0, membre = 1, metier = passant.metier, role = "femme", ouvrage = forge };
            return new EtatDeLaVille
            {
                Cite = cite, Metiers = metiers, Site = site, Livre = Livre(), Plan = Plan(), MaisonSur = lot => debout.TryGetValue(lot, out var l) ? l : null, RuineSur = lot => cite.Ruines.Find(r => r.Lot == lot),
                Libre = l => !debout.ContainsKey(l.Rang) && !cite.Puits.Contains(l.Rang) && !cite.Chantiers.Exists(c => c.Ouvrage == ClientCite.MAISON && c.Lot == l.Rang) && !cite.Promis.Contains((ClientCite.MAISON, l.Rang)),
                Foyers = lot => Loges(metiers, lot), Dehors = lot => lot == passant.lot ? new[] { (passant, "Porte des outils à la halle"), (femme, "Cherche l'eau au puits") } : new (Personne, string)[0], Suivi = cle => cle == passant.Cle ? (passant, "Porte des outils à la halle") : cle == femme.Cle ? (femme, "Cherche l'eau au puits") : default,
            };
        }
        // Ceux d'une maison : les gens de ses ateliers et de sa boutique, puis des paysans.
        static IReadOnlyList<(string metier, int ouvrage, int foyers)> Loges(MetiersLus m, int lot)
        {
            var logis = m.Logis.Find(l => l.Lot == lot); if (logis == null) return new (string, int, int)[0]; var dits = new List<(string, int, int)>(); long reste = logis.Foyers;
            for (int k = 0; k < m.Ateliers.Count; k++) if (m.Ateliers[k].Lot == lot) { long n = Math.Min(reste, m.Ateliers[k].Foyers - m.Ateliers[k].Renfort); if (n > 0) dits.Add((m.Ateliers[k].Metier, k, (int)n)); reste -= n; }
            for (int k = 0; k < m.Boutiques.Count; k++) if (m.Boutiques[k].Lot == lot) { long n = Math.Min(reste, m.Boutiques[k].Foyers); if (n > 0) dits.Add(("marchands", m.Ateliers.Count + k, (int)n)); reste -= n; }
            if (reste > 0) dits.Add((PeupleDeLaCite.PAYSANS, -1, (int)reste)); return dits;
        }
        // Le forgeron de la ville figée, celui que l'écran peut suivre ; et la maison où il travaille.
        public static long Passant(EtatDeLaVille v) => (long)Forge(v) * 1000; public static int Forge(EtatDeLaVille v) => v.Metiers.Ateliers.Find(a => a.Usage == "forge" && a.Ouvert && a.Lot >= 0).Lot;

        // Le même état, ce que ce devis chiffre choisi par le joueur.
        public static EtatDeLaVille Choisir(string cas, EtatDeLaVille etat = null)
        {
            var v = etat ?? Etat(); var d = Devis(cas); v.Viser((d.Ouvrage, d.Lot)); if (d.Usage != null) v.Choisir(d.Usage); v.Devis = d; return v;
        }
    }
}
