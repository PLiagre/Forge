using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Interface;
using Forge.Pont;

namespace Forge.Montagne
{
    // Les mots des travaux : ce qu'est la maison ou l'ouvrage choisi, ce que son devis coûte et change, ce qu'un atelier y ferait, où en est un chantier, et pourquoi le monde refuse.
    // Chaque nombre vient du devis ou du chantier servis.
    public static class MotsDesTravaux
    {
        public const string BATIR = "Bâtir", AMELIORER = "Améliorer", AMENAGER = "Aménager", AGRANDIR = "Agrandir", RELEVER = "Relever", CREUSER = "Creuser", REPARER = "Réparer", REPARATION = "Réparation des murs";

        // ---------- Ce qu'on a choisi ----------

        public static string IlYA(long jours) => jours <= 0 ? "aujourd'hui" : jours == 1 ? "hier" : "il y a " + TexteDuMonde.Jours(jours);
        // Où l'on est, d'après le nom du quartier : « aux Tanneurs », « au Levant », « à Saint-Léger », « rue Basse », « faubourg d'Italie ».
        public static string Quartier(SiteLu s, LotDuSite l)
        {
            string nom = s.Zones[l.Zone].Nom; bool Dit(string debut) => nom.StartsWith(debut, StringComparison.Ordinal);
            return Dit("La rue ") || Dit("Le faubourg ") ? nom.Substring(3) : Dit("Les ") ? "aux " + nom.Substring(4) : Dit("Le ") ? "au " + nom.Substring(3) : Dit("La ") ? "à la " + nom.Substring(3) : "à " + nom;
        }
        // Une maison par son niveau et ce qu'on y fait.
        public static string Nommer(CiteLue c, int niveau, string usage) => usage == ClientCite.PUITS ? c.Usages[usage] : c.Niveaux[niveau - 1] + ", " + c.Usages[usage].ToLowerInvariant();
        // Ce qu'un chantier bâtit.
        public static string Nommer(ChantierLu c, CiteLue cite, SiteLu s) => c.Ouvrage == ClientCite.FORTERESSE ? "Château : " + MotsDuPlan.EnMinuscule(s.EtapesDeLaForteresse[c.Vers - 1]) : c.Ouvrage == ClientCite.ENCEINTE ? s.Enceintes[c.Vers - 1].Nom : c.Ouvrage == ClientCite.REPARATION ? c.EtapeDite : Nommer(cite, c.Vers, c.Usage);

        // ---------- Les murs abîmés ----------

        // Où est un pan de mur : près de la porte la plus proche de son milieu.
        public static string Situer(DegatLu d, CiteLue c, SiteLu s)
        {
            if (d.Genre == ClientCite.PORTE) return d.Nom ?? "Porte du château"; string pres = null; double loin = double.MaxValue; foreach (var (nom, ou) in s.Enceintes[c.Enceinte - 1].Portes) { double x = ou.x - d.X, y = ou.y - d.Y, m = x * x + y * y; if (m < loin) { loin = m; pres = nom; } } return pres == null ? "Mur" : "Mur, près de : " + pres;
        }
        public static string Etat(DegatLu d) => d.Reste > 0 ? d.Genre == ClientCite.PORTE ? "entamée" : "entamé" : d.Genre == ClientCite.PORTE ? "brisée" : "percé";
        // Les pires d'abord : ce qui est ouvert, puis ce qui en tient le moins.
        public static List<LigneDite> DesDegats(CiteLue c, SiteLu s) => c.Degats.OrderBy(d => d.Reste).ThenBy(d => d.Genre, StringComparer.Ordinal).ThenBy(d => d.Rang).Select(d => new LigneDite
        {
            Cle = "degat:" + d.Genre + ":" + d.Rang, Icone = SignesDeLaVille.MURS, Libelle = Situer(d, c, s), Mesures = new[] { Etat(d) }, Part = (float)d.Reste, Ton = d.Reste > 0 ? Ton.Attention : Ton.Mauvais, Note = "Abîm" + (d.Genre == ClientCite.PORTE ? "ée " : "é ") + IlYA(d.IlYAJours) + ". Il en tient encore " + MotsDuLivre.Centieme(d.Reste) + ".",
        }).ToList();

        // ---------- Un devis ----------

        // Ce que ça coûte ; sous chaque matière, ce que la ville en a.
        public static List<LigneDite> DuCout(DevisDeChantier d, CiteLue c)
        {
            var page = new List<LigneDite> { new LigneDite { Cle = "duree", Icone = SignesDeLaVille.JOURS, Libelle = "Durée", Mesures = new[] { TexteDuMonde.Jours(d.Jours) } }, new LigneDite { Cle = "bras", Icone = SignesDeLaVille.BRAS, Libelle = "Ouvriers", Mesures = new[] { TexteDuMonde.Nombre(d.BrasParJour) + " bras par jour" } } };
            page.Add(new LigneDite { Cle = "grain", Icone = SignesDeLaVille.GRAIN, Libelle = "Grain des journées", Mesures = new[] { TexteDuMonde.Masse(d.GrainKg) }, Note = (d.AvanceKg < d.GrainKg ? "Dont " + TexteDuMonde.Masse(d.AvanceKg) + " au grenier pour commencer.\n" : "") + "Au grenier : " + TexteDuMonde.Masse(c.GrenierKg) + (c.PromisKg > 0 ? ", dont " + TexteDuMonde.Masse(c.PromisKg) + " promis aux chantiers." : ".") });
            if (d.BoisKg > 0) page.Add(new LigneDite { Cle = "bois", Icone = SignesDeLaVille.Matiere("bois"), Libelle = "Bois à abattre", Mesures = new[] { TexteDuMonde.Masse(d.BoisKg) }, Note = "Sur pied : " + TexteDuMonde.Masse(c.BoisSurPiedKg) + "." });
            if (d.PlanchesKg > 0) page.Add(new LigneDite { Cle = "planches", Icone = SignesDeLaVille.Matiere("planches"), Libelle = "Planches de la halle", Mesures = new[] { TexteDuMonde.Masse(d.PlanchesKg) } });
            if (d.PierreKg > 0) page.Add(new LigneDite { Cle = "pierre", Icone = SignesDeLaVille.Matiere("pierre"), Libelle = "Pierre à tirer", Mesures = new[] { TexteDuMonde.Masse(d.PierreKg) }, Note = "En place : " + TexteDuMonde.Masse(c.PierreEnPlaceKg) + "." });
            return page;
        }

        // Ce que des travaux changent au monde ; `nommer` : dire aussi lesquels.
        public static List<LigneDite> DesEffets(IEnumerable<EffetDeLaCite> effets, bool nommer = false) => effets.Select(e => new LigneDite { Cle = "effet:" + e.Source + ":" + e.Grandeur, Icone = MotsDuPays.IconeDuModificateur(e.Grandeur), Libelle = e.GrandeurDite, Mesures = nommer ? new[] { e.Nom, TexteDuMonde.Pourcentage(e.Valeur) } : new[] { TexteDuMonde.Pourcentage(e.Valeur) }, Ton = MotsDuPays.TonDuModificateur(e.Grandeur, e.Valeur) }).ToList();

        // Ce qu'un atelier ferait à cette place, ce que la ville en tirerait, ce qu'il lui faudrait, et où passerait la journée de ses gens.
        public static List<LigneDite> DeLAtelier(AtelierPrevu a)
        {
            var page = new List<LigneDite> { new LigneDite { Cle = "ouvrage", Icone = SignesDeLaVille.Matiere(a.Produit), Libelle = a.ProduitDit, Mesures = new[] { MotsDuLivre.Peser(a.KgParJour) + " par jour" }, Note = TexteDuMonde.Nombre(a.Bras) + " bras.\n" + (Utile(a) ? Servir(a) : ""), Faute = Utile(a) ? null : Servir(a) } };
            foreach (var m in a.Matieres) page.Add(new LigneDite { Cle = "besoin:" + m.Matiere, Icone = SignesDeLaVille.Matiere(m.Matiere), Libelle = "Il lui faut : " + m.Nom.ToLowerInvariant(), Mesures = new[] { MotsDuLivre.Peser(m.KgParJour) + " par jour" } });
            var parts = new[] { ("à l'établi", a.ALEtabli), ("à chercher la matière", a.ALaMatiere), ("à porter leur ouvrage à la halle", a.ALaHalle), ("à porter l'eau", a.ALEau), ("en chemin", a.EnChemin) };
            page.Add(new LigneDite { Cle = "journee", Icone = SignesDeLaVille.CHEMIN, Libelle = "Leur journée à l'établi", Mesures = new[] { MotsDuPlan.Part(a.ALEtabli) }, Part = (float)a.ALEtabli, Note = MotsDuLivre.Phrase(EnParts(parts)) + "\nHalle à " + TexteDuMonde.Nombre((long)Math.Round(a.HalleM)) + " m, rivière à " + TexteDuMonde.Nombre((long)Math.Round(a.RiviereM)) + " m.", Faute = a.DansLesMurs ? null : "Hors les murs : un siège le fermerait." });
            return page;
        }
        // Son ouvrage servirait, en tout ou en partie.
        static bool Utile(AtelierPrevu a) => a.UtileKgParJour >= a.KgParJour / 100;
        // À quoi servirait son ouvrage, les autres ateliers de la ville travaillant : tout, une part, ou rien, et ce qui l'en empêche.
        public static string Servir(AtelierPrevu a)
        {
            string manque = "La ville en manque de " + MotsDuLivre.Peser(a.ManqueKgParJour) + " par jour"; bool rien = !Utile(a);
            if (a.Frein == null) return manque + " : tout servira."; if (a.Frein == AtelierPrevu.HALLE_PLEINE) return rien ? "La ville n'en manque pas : son ouvrage resterait à la halle." : manque + " : le reste attendrait à la halle.";
            string faute = "faute " + MotsDuLivre.De(a.Matieres.First(m => m.Matiere == a.Frein).Nom.ToLowerInvariant()); return manque + ", mais " + faute + (rien ? ", il n'y changerait rien." : ", il n'en ferait que " + MotsDuLivre.Peser(a.UtileKgParJour) + ".");
        }
        // Des parts d'un tout, de la plus grande à la plus petite ; celles qui n'atteignent pas un centième se taisent.
        static string EnParts(params (string dite, double part)[] parts) => string.Join(", ", parts.Where(p => p.part >= 0.01).OrderByDescending(p => p.part).Select(p => Math.Round(p.part * 100).ToString("0") + "\u00A0% " + p.dite));

        // Pourquoi le monde ne prend pas l'ordre ; nul s'il le prend.
        public static string Refus(string raison) => raison == null ? null : TexteDuMonde.Interdit(raison) == null && TexteDuMonde.SansUnite(raison) == null ? "Impossible : " + raison + "." : "Le monde refuse ce chantier.";

        // ---------- Un chantier ouvert ----------

        // Les étapes qu'il passe, ce qu'on lui a livré, ses bras, ce qui lui reste, ce qui l'arrête.
        public static List<LigneDite> DesEtapes(ChantierLu c) => c.Etapes.Where(e => e.Prevue).Select(e => new LigneDite { Cle = "etape:" + e.Nom, Icone = e.Part >= 1 ? "AlertesEtOrdres/coche" : e.Part > 0 ? SignesDeLaVille.CHANTIER : SignesDeLaVille.JOURS, Libelle = e.Dite, Mesures = new[] { e.Part <= 0 ? "à venir" : e.Part >= 1 ? "faite" : MotsDuLivre.Centieme(e.Part) }, Part = (float)e.Part }).ToList();
        public static List<LigneDite> DesLivraisons(ChantierLu c)
        {
            var page = new List<LigneDite>(); void Livrer(string cle, string nom, double livre, double kg) { if (kg > 0) page.Add(new LigneDite { Cle = "livre:" + cle, Icone = SignesDeLaVille.Matiere(cle), Libelle = nom, Mesures = new[] { TexteDuMonde.Masse(livre) }, Part = (float)(livre / kg), Note = TexteDuMonde.Masse(livre) + " sur " + TexteDuMonde.Masse(kg) + "." }); }
            Livrer("bois", "Bois livré", c.BoisLivreKg, c.BoisKg); Livrer("planches", "Planches livrées", c.PlanchesLivreesKg, c.PlanchesKg); Livrer("pierre", "Pierre livrée", c.PierreLivreeKg, c.PierreKg); return page;
        }
        public static List<LigneDite> DuReste(ChantierLu c) => new List<LigneDite>
        {
            new LigneDite { Cle = "reste", Icone = SignesDeLaVille.JOURS, Libelle = "Reste", Mesures = new[] { TexteDuMonde.Jours(c.JoursRestants) } }, new LigneDite { Cle = "grain", Icone = SignesDeLaVille.GRAIN, Libelle = "Grain des journées à venir", Mesures = new[] { TexteDuMonde.Masse(c.GrainRestantKg) } },
            new LigneDite { Cle = "bras", Icone = SignesDeLaVille.BRAS, Libelle = "Au travail hier", Mesures = new[] { c.Bras > 0 ? TexteDuMonde.Nombre(c.Bras) + " bras" : "personne" }, Faute = c.Arret == null ? null : Arret(c.Arret), Note = c.Arret == null && c.Bras <= 0 ? "Les premiers bras arrivent au jour suivant." : null },
        };

        // Pourquoi personne n'a travaillé : les mots du monde, dits au joueur.
        public static string Arret(string motif)
        {
            switch (motif)
            {
                case "sans_grain": return "À l'arrêt : le grenier n'a plus de quoi payer les journées.";
                case "sans_bras": return "À l'arrêt : tous les bras sont pris.";
                case "reserve": return "À l'arrêt : il ne reste au grenier que la réserve que vous gardez.";
                case "place_assiegee": return "À l'arrêt : la place est assiégée.";
                case "payeur_absent": return "À l'arrêt : personne ne paie.";
                default: return "À l'arrêt : le monde ne sait pas qui pourrait y travailler.";
            }
        }
    }
}
