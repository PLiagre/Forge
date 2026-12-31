using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using Chiffre = System.ValueTuple<string, string, Forge.Interface.Ton, Forge.Interface.Bulle>;

namespace Forge.Interface
{
    // Les mots et les signes de la guerre, les mêmes dans la fenêtre d'une bataille, la fiche d'une armée et la page d'une province. Un chiffre est un signe, sa valeur, son
    // ton et son infobulle ; la valeur vient du monde, et ce qu'elle veut dire est à l'infobulle.
    public static class MotsDeLaGuerre
    {
        internal const string GARNISON = "Bataille/garnison", MURS = "Cabinet/murs", BRECHE = "Bataille/breche", PORTE = "Bataille/porte", ECHELLE = "Bataille/echelle", BELIER = "Bataille/belier", MACHINE = "Bataille/machine", CAPITAINE = "Bataille/capitaine", MELEE = "Bataille/melee", ENGAGER = "AlertesEtOrdres/bataille", RELEVER = "Bataille/reparer";

        // « à Lyon », « au Puy », « dans la campagne de Chambéry, au nord-est ».
        public static string A(string lieu) => MotsDuPays.EnCampagne(lieu) ? "dans la " + char.ToLowerInvariant(lieu[0]) + lieu.Substring(1) : lieu.StartsWith("Le ", StringComparison.Ordinal) ? "au " + lieu.Substring(3) : lieu.StartsWith("Les ", StringComparison.Ordinal) ? "aux " + lieu.Substring(4) : "à " + lieu;
        internal static string Compte(long n, string un, string plusieurs) => TexteDuMonde.Nombre(n) + " " + (n > 1 ? plusieurs : un);
        static string Compter(long n, string un, string plusieurs, bool court) => court ? TexteDuMonde.Nombre(n) : Compte(n, un, plusieurs);
        internal static string IlYA(long jours) => jours <= 0 ? "aujourd'hui" : "il y a " + TexteDuMonde.Jours(jours);
        internal static string Dans(long jours) => jours <= 1 ? "demain" : "dans " + TexteDuMonde.Jours(jours);
        static string Mot(string cle) => cle == "ete" ? "Été" : MotsDuPays.Phrase(cle.Replace('_', ' ')).TrimEnd('.');

        // Un chef qui se bat à la tête de ses hommes : son signe, ce qu'il advient de lui, et le ton de ce sort. Rien pour celui qui est resté chez lui.
        internal static (string signe, string sort, Ton ton) DuChef(ChefDeCamp chef, bool finie) => !chef.Present ? (null, null, Ton.Normal) : chef.Sort == ChefDeCamp.TUE ? ("Grandeurs/tombe", "y laisse la vie", Ton.Mauvais) : chef.Sort == ChefDeCamp.BLESSE ? ("Bataille/blesse", "une blessure", Ton.Mauvais) : finie ? (CAPITAINE, "indemne", Ton.Bon) : (CAPITAINE, "en personne", Ton.Normal);

        // Une maison que la carte ne nomme pas : le nom qu'elle tient de son siège ou, si elle l'a perdu, celui que son chef porte encore (« Guilhem, seigneur de Lyon »).
        public static string NomDuSeigneur(MaisonLue m) { if (m?.Nom != null) return m.Nom; int i = m?.Chef == null ? -1 : m.Chef.IndexOf(", ", StringComparison.Ordinal); return i < 0 ? null : MotsDuPays.Phrase(m.Chef.Substring(i + 2)).TrimEnd('.'); }

        // Ce qu'une bataille a donné au joueur : 1 gagnée, -1 perdue, 0 tant qu'elle dure ou s'il n'y était pas. Et comment elle se nomme.
        internal static int Issue(EtatDuPays e, EngagementLu b) => b.Issue == null || !(e.MonCamp(b) is CampEngage mien) ? 0 : b.Issue.Vainqueur == mien.Numero ? 1 : -1;
        internal static string Titre(EtatDuPays e, EngagementLu b) { string ou = e.NomDuLieu(b); int issue = Issue(e, b); return issue > 0 ? "Victoire " + A(ou) : issue < 0 ? "Défaite " + A(ou) : b.Assaut != null ? "Assaut " + DossierTerritoire.De(ou) : "Bataille " + A(ou); }
        internal static string Signe(int issue) => issue > 0 ? "Bataille/victoire" : issue < 0 ? "Bataille/defaite" : ENGAGER;
        // Une bataille en peu de lignes : qui s'y bat et à combien ; livrée, qui l'emporte, ses morts et depuis quand.
        internal static Bulle DeLaBataille(EtatDuPays e, EngagementLu b, string touche = null)
        {
            var mien = e.MonCamp(b); var un = mien ?? b.Camps[0]; var autre = b.Contre(un); var bulle = new Bulle(Titre(e, b), b.Retient ? "Le monde attend qu'elle soit livrée." : null, touche); foreach (var c in new[] { un, autre }) bulle.Ligne(e.NomDe(c.Maison), MotsDuPays.Hommes(c.Hommes));
            if (b.Issue == null) return bulle; if (mien == null) bulle.Ligne("Vainqueur", e.NomDe(b.Camps[b.Issue.Vainqueur].Maison)); return bulle.Ligne("Morts", TexteDuMonde.Nombre(un.Bilan.Morts + autre.Bilan.Morts)).Ligne("Livrée", IlYA(e.Tick - b.Tick));
        }

        // Ce que le lieu dit : son relief et ses hauteurs, la saison, le sol, l'eau et les bois quand il y en a.
        internal static Chiffre[] DuLieu(LieuDeBataille l)
        {
            if (l == null) return new Chiffre[] { ("ModesDeCarte/relief", MotsDuPays.ABSENTE, Ton.Sourd, new Bulle("Le lieu", MotsDuPays.EN_LECTURE)) };
            bool neige = l.Sol == LieuDeBataille.NEIGE, boue = l.Sol == LieuDeBataille.BOUE; var dits = new List<Chiffre>
            {
                ("ModesDeCarte/relief", Mot(l.Relief), Ton.Titre, new Bulle("Relief").Ligne("Hauteurs", TexteDuMonde.Nombre(l.Hauteurs))), (MotsDuPays.IconeDuTemps(l.Saison), Mot(l.Saison), Ton.Titre, new Bulle("Saison")),
                (neige ? "Temps/neige" : boue ? "Temps/pluie" : "Cabinet/pas", neige ? "Neige" : boue ? "Boue" : "Sol sec", neige || boue ? Ton.Attention : Ton.Titre, new Bulle("Sol", neige || boue ? "On y marche moins vite, à cheval surtout." : "Rien n'y retient la marche.")),
            };
            if (l.LargeurDeLEau > 0) dits.Add(("Bataille/riviere", "Rivière", Ton.Titre, new Bulle("Rivière", "Elle se passe à gué, bien plus lentement.").Ligne("Large de", TexteDuMonde.Nombre((long)Math.Round(l.LargeurDeLEau)) + " m")));
            if (l.Bois > 0) dits.Add(("Bataille/bois", TexteDuMonde.Nombre(l.Bois) + " bois", Ton.Titre, new Bulle("Bois", "Ils abritent des traits et retiennent les cavaliers."))); return dits.ToArray();
        }

        // Une place : qui la défend, ses murs et leurs brèches. `mauvaises` : ces brèches ouvrent la place du joueur. `court` : le nombre seul, là où le signe suffit.
        internal static Chiffre Garnison(long hommes) => (GARNISON, TexteDuMonde.Nombre(hommes), Ton.Titre, new Bulle("Garnison", "Ceux qui défendent la place.").Ligne("Défenseurs", TexteDuMonde.Nombre(hommes)));
        internal static Chiffre Murs(bool muree, long metres = 0)
        {
            var b = new Bulle("Murs", muree ? "On n'entre que par une brèche, une porte ou une échelle." : "Rien ne ferme la place."); if (muree && metres > 0) b.Ligne("Longueur", TexteDuMonde.Nombre(metres) + " m"); return (MURS, !muree ? "Sans mur" : metres > 0 ? TexteDuMonde.Nombre(metres) + " m" : "Murée", Ton.Titre, b);
        }
        internal static Chiffre Breches(long n, bool mauvaises, bool court = false) => (BRECHE, Compter(n, "brèche", "brèches", court), n == 0 ? Ton.Sourd : mauvaises ? Ton.Mauvais : Ton.Bon, new Bulle("Brèches", "Pans de mur que les machines ont ouverts.").Ligne("Ouvertes", TexteDuMonde.Nombre(n)));
        // Ce que l'assaillant a bâti devant elle.
        internal static Chiffre[] Ouvrages(long echelles, long beliers, long machines, bool court = false) => new Chiffre[]
        {
            (ECHELLE, Compter(echelles, "échelle", "échelles", court), echelles == 0 ? Ton.Sourd : Ton.Titre, new Bulle("Échelles", "On y monte au mur.").Ligne("Prêtes", TexteDuMonde.Nombre(echelles))),
            (BELIER, Compter(beliers, "bélier", "béliers", court), beliers == 0 ? Ton.Sourd : Ton.Titre, new Bulle("Béliers", "Ils enfoncent les portes.").Ligne("Prêts", TexteDuMonde.Nombre(beliers))),
            (MACHINE, Compter(machines, "machine", "machines", court), machines == 0 ? Ton.Sourd : Ton.Titre, new Bulle("Machines", "Elles ouvrent des brèches, jour après jour.").Ligne("Prêtes", TexteDuMonde.Nombre(machines))),
        };
        internal static Chiffre[] DeLaPlace(AssautLu a, bool mienne) => new[] { Murs(a.Muree), Breches(a.Breches, mienne) }.Concat(Ouvrages(a.Echelles, a.Beliers, a.Machines)).ToArray();
        // Un siège en six nombres : la garnison, les murs et leurs brèches, puis ce que l'assiégeant a bâti.
        internal static Chiffre[] DuSiege(SiegeLu s, bool mienne) => new[] { Garnison(s.Garnison), Murs(s.Muree, s.MursM), Breches(s.Breches, mienne, true) }.Concat(Ouvrages(s.Travaux.Echelles, s.Travaux.Beliers, s.Travaux.Machines, true)).ToArray();
        // Le prochain ouvrage des assiégeants : son signe et son nom ; nuls quand ils ont tout.
        internal static (string icone, string nom)? Prochain(TravauxDuSiege t) => t?.Ouvrage == null ? ((string, string)?)null : t.Ouvrage == TravauxDuSiege.ECHELLE ? (ECHELLE, "Prochaine échelle") : t.Ouvrage == TravauxDuSiege.BELIER ? (BELIER, "Prochain bélier") : (MACHINE, "Prochaine machine");
        internal static Bulle DuProchain(TravauxDuSiege t) => new Bulle(Prochain(t)?.nom).Ligne("Prêt" + (t.Ouvrage == TravauxDuSiege.BELIER ? "" : "e"), Dans(t.JoursRestants)).Ligne("Bras au travail", TexteDuMonde.Nombre(t.Bras));

        // La place tenue ou prise, et ce que l'assaut lui a coûté : ce qu'il a épargné ne s'écrit pas, l'infobulle de la place compte tout. `mien` : le camp du joueur, nul s'il n'y était pas.
        internal static Chiffre[] DuSac(EngagementLu b, CampEngage mien)
        {
            bool prise = b.PlacePrise; var d = b.Assaut.Dommages; string pans = TexteDuMonde.Nombre(d.Pans), portes = TexteDuMonde.Nombre(d.Portes), brulees = TexteDuMonde.Nombre(d.Brulees), sac = MotsDuPays.Masse(d.SacKg);
            var dits = new List<Chiffre> { (prise ? PORTE : GARNISON, prise ? "Place prise" : "Place tenue", mien == null ? Ton.Titre : mien.Assaillant == prise ? Ton.Bon : Ton.Mauvais, new Bulle(prise ? "Place prise" : "Place tenue", prise ? "L'assaillant est entré dans la place." : "L'assaillant n'est pas entré dans la place.").Ligne("Pans de mur abattus", pans).Ligne("Portes enfoncées", portes).Ligne("Maisons brûlées", brulees).Ligne("Grain emporté", sac)) };
            if (d.Pans > 0) dits.Add((BRECHE, Compte(d.Pans, "pan abattu", "pans abattus"), Ton.Titre, new Bulle("Murs").Ligne("Pans abattus", pans))); if (d.Portes > 0) dits.Add((PORTE, Compte(d.Portes, "porte enfoncée", "portes enfoncées"), Ton.Titre, new Bulle("Portes").Ligne("Enfoncées", portes)));
            if (d.Brulees > 0) dits.Add(("AlertesEtOrdres/incendie", Compte(d.Brulees, "maison brûlée", "maisons brûlées"), Ton.Titre, new Bulle("Maisons").Ligne("Brûlées", brulees))); if (d.SacKg > 0) dits.Add(("BarreDuPays/grain", sac + " de grain", Ton.Titre, new Bulle("Sac de la place").Ligne("Grain emporté", sac))); return dits.ToArray();
        }
        internal static Chiffre VivresPris(double kg) => ("BarreDuPays/grain", MotsDuPays.Masse(kg), Ton.Titre, new Bulle("Vivres pris", "Le vaincu les a laissés au vainqueur.").Ligne("Vivres", MotsDuPays.Masse(kg)));

        // Comment une bataille a fini.
        internal static (string icone, string mot, string dit) Fin(string regle) => regle == IssueDeBataille.DEROUTE ? ("Bataille/deroute", "Déroute", "Le camp vaincu a pris la fuite.") : regle == IssueDeBataille.REPLI ? ("Bataille/replier", "Repli", "Le camp vaincu s'est retiré en ordre.") : ("Bataille/nuit", "Nuit tombée", "La nuit a séparé les deux camps.");
        // Le ton d'un avis suit sa clé ; une clé neuve se lit sans couleur.
        internal static Ton DeLAvis(string cle) => cle == AvisDuCapitaine.PERDU ? Ton.Mauvais : cle == AvisDuCapitaine.HASARDEUX || cle == AvisDuCapitaine.INCERTAIN ? Ton.Attention : cle == AvisDuCapitaine.FAVORABLE || cle == AvisDuCapitaine.SUR ? Ton.Bon : Ton.Normal;
        internal static Bulle Dire(AvisDuCapitaine a)
        {
            var b = new Bulle("Avis de votre capitaine", MotsDuPays.Phrase("un assaut " + a.Mot)).Ligne("Vos hommes", TexteDuMonde.Nombre(a.Hommes)).Ligne("Garnison", TexteDuMonde.Nombre(a.Garnison)); if (a.Rapport is double r) b.Ligne("Votre force, pour une chance sur deux", MotsDuPays.Part(r), DeLAvis(a.Cle)); return b.Ligne("Échelles et béliers", a.Pret ? "prêts" : "il en manque", a.Pret ? Ton.Bon : Ton.Attention);
        }
    }
}
