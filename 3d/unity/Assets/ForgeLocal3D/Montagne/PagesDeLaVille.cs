using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;

namespace Forge.Montagne
{
    // Les pages de la ville au volet. Au rail : ce qu'elle est, ses métiers et sa halle, son grain, son plan, les consignes du joueur, ses travaux. Hors du rail : la maison, la parcelle,
    // l'ouvrage ou le passant qu'il vient de choisir. Chacune écrit ce que le monde en sert ; ce qui ne tient pas sur une ligne se lit dans son infobulle.
    public sealed class PagesDeLaVille
    {
        public const string VILLE = "La ville", METIERS = "Métiers", HALLE = "Halle", MATIERES = "Matières", GRAIN = "Grain", GRENIER = "Grenier du maître", PLAN = "Plan", MALHEURS = "Feux et fièvres", CONSIGNES = "Consignes", TRAVAUX = "Travaux", HABITANTS = "Habitants", PLACE = "Cette place",
            MAISON = "Maison", PARCELLE = "Parcelle", OUVRAGE = "Ouvrage", PASSANT = "Passant", CHATEAU = "Château", MURS = "Murs", MOINS = "Moins de réserve", PLUS = "Plus de réserve", ATTENTE = "Le monde fait le compte…";
        // Les vues du plan, un onglet chacune, au nom que le monde leur donne.
        public static readonly (string vue, string nom)[] VUES = { (ClientQuartiers.EAU, "L'eau"), (ClientQuartiers.FOULE, "La foule"), (ClientQuartiers.FIEVRE, "La fièvre"), (ClientQuartiers.FEU, "Le feu"), (ClientQuartiers.CHEMINS, "Les chemins") };
        // Ce qui sert à tous d'abord, puis les ateliers, dans l'ordre du monde.
        static readonly string[] D_ABORD = { "logis", "echoppe", "etable", ClientCite.PUITS }; static readonly HashSet<string> AU_FEMININ = new HashSet<string> { "echoppe", "etable", "scierie", "forge", "tannerie" };
        const float JAUGE = 56;

        public readonly IReadOnlyList<Page> Pages; public readonly Page Maison, Parcelle, Ouvrage, Passant;
        readonly EtatDeLaVille v; readonly MainDansLaVille m; DevisDeChantier dernier; LivreLu confieesSur; List<string> confiees; // ce que le joueur vient de confier aux syndics, tant qu'un livre neuf ne le dit pas

        public PagesDeLaVille(EtatDeLaVille etat, MainDansLaVille main)
        {
            v = etat; m = main; Onglet Ouvrer() => new Onglet(TRAVAUX, "Cabinet/construire", LaCible); Onglet LaPlace() => new Onglet(PLACE, "Cabinet/plan", Place);
            Pages = new[]
            {
                new Page(VILLE, SignesDeLaVille.VILLE, "1", new Onglet(VILLE, SignesDeLaVille.VILLE, LaVille)) { Titre = () => v.Cite?.Nom ?? VILLE },
                new Page(METIERS, "Cabinet/forge", "2", new Onglet(METIERS, "Cabinet/forge", LesMetiers), new Onglet(HALLE, SignesDeLaVille.HALLE, LaHalle), new Onglet(MATIERES, "Matieres/bois", LesMatieres)),
                new Page(GRAIN, SignesDeLaVille.GRENIER, "3", new Onglet(HABITANTS, SignesDeLaVille.HABITANTS, f => { if (!Absent(f, v.Livre, v.SansLivre)) LeGrain(f, MotsDuLivre.DuPanier(v.Livre)); }), new Onglet(GRENIER, "Cabinet/couronne", f => { if (!Absent(f, v.Livre, v.SansLivre)) LeGrain(f, MotsDuLivre.DuGrenier(v.Livre)); })),
                new Page(PLAN, "Cabinet/plan", "V", VUES.Select(x => new Onglet(x.nom, SignesDeLaVille.Vue(x.vue), f => LePlan(f, x.vue))).Append(new Onglet(MALHEURS, SignesDeLaVille.MORTS, LesMalheurs)).ToArray()),
                new Page(CONSIGNES, SignesDeLaVille.CONSIGNE, "4", new Onglet(CONSIGNES, SignesDeLaVille.CONSIGNE, LesConsignes)), new Page(TRAVAUX, "Cabinet/construire", "B", new Onglet(TRAVAUX, "Cabinet/construire", LesTravaux)),
            };
            Maison = new Page(MAISON, SignesDeLaVille.LOGIS, null, Ouvrer(), new Onglet(HABITANTS, SignesDeLaVille.HABITANTS, LesHabitants), LaPlace()) { Titre = () => UsageActuel == null ? MAISON : v.Cite.Usages[UsageActuel], Icone = () => SignesDeLaVille.Usage(UsageActuel) };
            Parcelle = new Page(PARCELLE, SignesDeLaVille.PARCELLE, null, Ouvrer(), LaPlace()) { Titre = () => v.Chantier != null ? MotsDesTravaux.Nommer(v.Chantier, v.Cite, v.Site) : Ruine != null ? "Maison brûlée" : "Parcelle libre", Icone = () => v.Chantier != null ? SignesDeLaVille.Usage(v.Chantier.Usage) : Ruine != null ? SignesDeLaVille.RUINE : SignesDeLaVille.PARCELLE };
            Ouvrage = new Page(OUVRAGE, SignesDeLaVille.CHATEAU, null, Ouvrer()) { Titre = () => Forteresse ? CHATEAU : MURS, Icone = () => Forteresse ? SignesDeLaVille.CHATEAU : SignesDeLaVille.MURS };
            Passant = new Page(PASSANT, SignesDeLaVille.HABITANTS, null, new Onglet(PASSANT, SignesDeLaVille.HABITANTS, LePassant)) { Titre = () => Suivi is Personne p && v.Metiers != null ? MotsDesGens.Nommer(p, v.Metiers) : PASSANT, Icone = () => Suivi is Personne p && v.Metiers != null ? MotsDesGens.Signe(p.metier, v.Metiers) : SignesDeLaVille.HABITANTS };
        }

        // La page de ce que le joueur a choisi ; nulle s'il n'a rien choisi.
        public Page Choisie => v.Passant != null ? Passant : v.Cible == null ? null : !v.Maison ? Ouvrage : v.MaisonSur(v.Cible.Value.lot) != null ? Maison : Parcelle;
        // La vue du plan que montre cet onglet ; nulle : aucune.
        public static string VueDe(Onglet o) => o == null ? null : VUES.FirstOrDefault(x => x.nom == o.Nom).vue;

        string UsageActuel => v.Maison ? v.MaisonSur(v.Cible.Value.lot)?.Usage : null; RuineLue Ruine => v.Maison ? v.RuineSur(v.Cible.Value.lot) : null; bool Forteresse => v.Cible?.ouvrage == ClientCite.FORTERESSE; Personne Suivi => v.Passant is long cle ? v.Suivi(cle).p : null;

        // ---------- Écrire des lignes ----------

        // `largeurs` : celle de chaque mesure, de gauche à droite ; 0 : elle se lit dans l'infobulle, sous le nom que l'en-tête lui donne ; -1 : celle de son texte. Une jauge se pose devant la dernière, comme le petit bouton
        // qui mène à ce qui en est la cause.
        void Ecrire(Feuille f, IEnumerable<LigneDite> lignes, params float[] largeurs)
        {
            string[] colonnes = null; int derniere = Array.FindLastIndex(largeurs, l => l != 0);
            foreach (var l in lignes)
            {
                if (l.EnTete) { colonnes = l.Mesures; f.Section(l.Libelle, string.Join(" · ", colonnes.Where((c, k) => k < largeurs.Length && largeurs[k] != 0).Select(c => c.ToLowerInvariant()))); continue; }
                var ton = l.Faute != null ? Ton.Mauvais : Ton.Normal; var cases = new List<Case> { Case.Icone(l.Icone, teinte: l.Classe < 0 ? (Color?)null : SocleInterface.TeintesDuPlan[l.Classe]), Case.Libelle(l.Libelle, ton) };
                for (int k = 0; k < largeurs.Length; k++) { if (largeurs[k] == 0) continue; if (k == derniere && l.Part is float part) cases.Add(Case.Jauge(part, JAUGE, ton)); if (k == derniere && l.Cause is LigneDite de) cases.Add(Case.Bouton(new Geste(de.Libelle, de.Icone, () => m.Suivre(de.Cle, de.Lieux), Dire(de)))); cases.Add(Case.Valeur(k < l.Mesures.Length ? l.Mesures[k] : null, l.Ton == Ton.Normal ? ton : l.Ton, largeurs[k])); }
                f.Rangee(l.Libelle, Dire(l, colonnes, largeurs), l.Lieux.Count > 0 ? () => m.Suivre(l.Cle, l.Lieux) : (Action)null, cases.ToArray());
            }
        }
        // L'infobulle d'une ligne : ce que la page n'a pas la place de montrer ; nulle, si elle montre tout.
        static Bulle Dire(LigneDite l, string[] colonnes = null, params float[] largeurs)
        {
            string texte = string.Join("\n", new[] { l.Note?.Trim('\n'), l.Phrase }.Where(t => !string.IsNullOrEmpty(t))); var b = new Bulle(l.Libelle, texte == "" ? null : texte).Non(l.Faute); bool caches = false;
            for (int k = 0; k < l.Mesures.Length; k++) if (l.Mesures[k] != null && k < largeurs.Length && largeurs[k] == 0) { caches = true; if (colonnes == null) b.Ligne(l.Mesures[k]); else b.Ligne(colonnes[k], l.Mesures[k]); }
            return texte == "" && l.Faute == null && !caches ? null : b;
        }
        // Vrai si le monde n'a encore rien servi de cette page ; elle dit alors pourquoi. Une lecture qui ne suit plus le monde reste, et le dit.
        static bool Absent(Feuille f, object lu, string absence)
        {
            if (lu == null) { f.Note(absence == null ? ATTENTE : TexteDuMonde.Absence(absence)); return true; } if (absence != null) f.Note("Ne suit plus le monde. " + TexteDuMonde.Absence(absence), Ton.Mauvais); return false;
        }
        static string Hectares(double m2) => (m2 / 10000).ToString("0", System.Globalization.CultureInfo.GetCultureInfo("fr-FR")) + " hectares";
        static string Etape(int etape, int toutes) => etape == 0 ? "rien encore" : "étape " + TexteDuMonde.Nombre(etape) + " sur " + TexteDuMonde.Nombre(toutes);

        // ---------- La ville ----------

        void LaVille(Feuille f)
        {
            var c = v.Cite; var s = v.Site; if (c == null || s == null) { f.Note(ATTENTE); return; }
            f.Mesure(HABITANTS, SignesDeLaVille.HABITANTS, TexteDuMonde.Nombre(c.Habitants), MotsDuLivre.Compter(c.Foyers, "foyer", "foyers"), Ton.Sourd, null, new Bulle(HABITANTS).Ligne("Foyers", TexteDuMonde.Nombre(c.Foyers)));
            long malades = v.Malades; if (malades > 0 || c.Ruines.Count > 0)
            {
                f.Section("Malheurs"); if (malades > 0) f.Ligne(SignesDeLaVille.FIEVRE, "Au lit, de fièvre", MotsDuLivre.Compter(malades, "malade", "malades"), Ton.Mauvais, new Bulle("Au lit, de fièvre", "Ni atelier, ni chantier, ni champ."));
                if (c.Ruines.Count > 0) Ecrire(f, new[] { MotsDuLivre.Mener(new LigneDite { Cle = "ruines", Icone = SignesDeLaVille.RUINE, Libelle = "Maisons brûlées", Mesures = new[] { MotsDuLivre.Compter(c.Ruines.Count, "ruine", "ruines") }, Ton = Ton.Mauvais, Note = "La dernière, " + MotsDesTravaux.IlYA(c.Ruines.Min(r => r.IlYAJours)) + "." }, c.Ruines.ConvertAll(r => new LieuDuLivre { Lot = r.Lot })) }, -1);
            }
            f.Section("Ouvrages"); f.Ligne(SignesDeLaVille.CHATEAU, s.NomDeLaForteresse, Etape(c.Forteresse, s.EtapesDeLaForteresse.Length), Ton.Sourd, new Bulle(CHATEAU, c.Forteresse > 0 ? s.EtapesDeLaForteresse[c.Forteresse - 1] + "." : null), () => m.Viser(ClientCite.FORTERESSE, -1));
            f.Ligne(SignesDeLaVille.MURS, c.Enceinte > 0 ? s.Enceintes[c.Enceinte - 1].Nom : "Un bourg sans murs", Etape(c.Enceinte, s.Enceintes.Count), Ton.Sourd, new Bulle(MURS, c.Enceinte > 0 ? s.Enceintes[c.Enceinte - 1].Nom + "." : null), () => m.Viser(ClientCite.ENCEINTE, -1));
            if (c.Puits.Count > 0) Ecrire(f, new[] { MotsDuLivre.Mener(new LigneDite { Cle = "puits", Icone = SignesDeLaVille.Usage(ClientCite.PUITS), Libelle = "Puits creusés", Mesures = new[] { TexteDuMonde.Nombre(c.Puits.Count) } }, c.Puits.ConvertAll(p => new LieuDuLivre { Lot = p })) }, -1);
            f.Section("Réserves"); f.Ligne(SignesDeLaVille.GRAIN, "Grain du maître", TexteDuMonde.Masse(c.GrenierKg), Ton.Normal, new Bulle("Grain du maître").Ligne("Promis aux chantiers", TexteDuMonde.Masse(c.PromisKg)));
            f.Ligne(SignesDeLaVille.Matiere("bois"), "Bois sur pied", TexteDuMonde.Masse(c.BoisSurPiedKg)); f.Ligne(SignesDeLaVille.Matiere("pierre"), "Pierre à tirer", TexteDuMonde.Masse(c.PierreEnPlaceKg)); LeSol(f, c, s);
            if (c.Effets.Count > 0) { f.Section("Ce que ses travaux changent"); Ecrire(f, MotsDesTravaux.DesEffets(c.Effets, true), 0, -1); }
        }
        void LeSol(Feuille f, CiteLue c, SiteLu s)
        {
            f.Section("Sol"); f.Ligne(SignesDeLaVille.PARCELLE, "Parcelles libres", TexteDuMonde.Nombre(s.Lots.Count(v.Libre)), Ton.Normal, new Bulle("Parcelles libres", "En clair sur le sol ; en rouge, la pente refuse.").Ligne("Sol libre au premier jour", Hectares(s.LibreM2) + " sur " + Hectares(s.ABatirM2)).Ligne("Dans les murs", Hectares(s.LibreDansLesMursM2)), v.Construit ? (Action)null : () => m.Ouvrir(TRAVAUX));
        }

        // ---------- Les métiers, la halle, le grain ----------

        void LesMetiers(Feuille f) { if (!Absent(f, v.Livre, v.SansLivre)) Ecrire(f, MotsDuLivre.DesMetiers(v.Livre), 0, 92, 126); }
        void LaHalle(Feuille f) { if (!Absent(f, v.Livre, v.SansLivre)) Ecrire(f, MotsDuLivre.DeLaHalle(v.Livre), 70, 0, 0, 44); }
        void LesMatieres(Feuille f) { if (!Absent(f, v.Livre, v.SansLivre)) Ecrire(f, MotsDuLivre.DesMatieres(v.Livre), 64, 64, 64); }
        void LeGrain(Feuille f, List<LigneDite> lignes) { var t = lignes[0]; f.Mesure(t.Libelle, t.Icone, t.Mesures[0], t.Mesures[1], t.Faute != null ? Ton.Mauvais : Ton.Sourd, null, Dire(t)); if (t.Faute != null) f.Note(t.Faute, Ton.Mauvais); Ecrire(f, lignes.Skip(1), 90); }

        // ---------- Le plan ----------

        // Une vue : ses quatre mots et la part des maisons qui les portent ; la maison montrée du doigt ; où aller voir le pire ; et ce que le plan promet.
        void LePlan(Feuille f, string vue)
        {
            var q = v.Plan; if (Absent(f, q, v.SansPlan)) return; int k = q.Vues.FindIndex(x => x.Vue == vue); if (k < 0) { f.Note("Le monde ne sert pas cette vue."); return; } var dit = q.Vues[k]; int toutes = Math.Max(1, q.Maisons.Count); f.Section(dit.Nom, null, new Bulle(dit.Nom, MotsDuLivre.Phrase(dit.Dit)));
            // Le pire mot que porte une maison mène à celles qui le portent.
            var pires = v.Livre == null ? null : MotsDuLivre.DesPires(v.Livre.Plan).Find(l => l.Cle == "vue:" + vue);
            for (int mot = 0; mot < dit.Mots.Count; mot++) { int n = q.Maisons.Values.Count(x => x.Classes[k] == mot); bool mene = n > 0 && pires != null && pires.Classe == mot && pires.Lieux.Count > 0; f.Rangee(dit.Mots[mot], mene ? new Bulle(dit.Mots[mot], pires.Phrase) : null, mene ? () => m.Suivre(pires.Cle, pires.Lieux) : (Action)null, Case.Icone(SignesDeLaVille.PASTILLE, teinte: SocleInterface.TeintesDuPlan[mot]), Case.Libelle(dit.Mots[mot]), Case.Jauge((float)n / toutes, 90), Case.Valeur(MotsDuLivre.Compter(n, "maison", "maisons"), Ton.Normal, 92)); }
            if (v.Jugee is int lot && q.Maisons.TryGetValue(lot, out var ici))
            {
                string mot = dit.Mots[ici.Classes[k]], usage = v.MaisonSur(lot)?.Usage, nom = usage == null ? MAISON : v.Cite.Usages[usage]; f.Section("Cette maison"); f.Rangee(nom, new Bulle(nom, "Ouvre sa page."), () => m.Viser(ClientCite.MAISON, lot), Case.Icone(SignesDeLaVille.Usage(usage)), Case.Libelle(nom), Case.Icone(SignesDeLaVille.PASTILLE, teinte: SocleInterface.TeintesDuPlan[ici.Classes[k]]), Case.Valeur(mot));
                if (MotsDuPlan.Mesurer(vue, ici.Mesures[k], q.Ans) is string mesure) f.Note(MotsDuLivre.Phrase(mesure));
            }
            if (v.Livre != null && vue == ClientQuartiers.EAU) { f.Section("Points d'eau"); Ecrire(f, MotsDuLivre.DesEaux(v.Livre.Plan), 0, 104); }
            f.Section("Si rien ne change, en " + TexteDuMonde.Nombre(q.Ans) + " ans"); Ecrire(f, MotsDuLivre.DesPromesses(q.Attendu), -1);
        }
        void LesMalheurs(Feuille f)
        {
            if (Absent(f, v.Livre, v.SansLivre)) return; f.Section(MALHEURS); var tous = MotsDuLivre.DesMalheurs(v.Livre.Plan); foreach (var l in tous) f.Nouvelle(l.Libelle, l.Icone, l.Libelle + " : " + l.Mesures[1], l.Mesures[0], Dire(l), l.Lieux.Count > 0 ? () => m.Suivre(l.Cle, l.Lieux) : (Action)null); if (tous.Count == 0) f.Note("Ni feu ni fièvre encore.");
        }

        // ---------- Les consignes ----------

        void LesConsignes(Feuille f)
        {
            var l = v.Livre; if (Absent(f, l, v.SansLivre)) return; string non = v.SansMain, moi = v.Cite.Joueur; long ici = v.Cite.CellId; if (non != null) f.Note(non); Bulle Consigne(string nom, string dit) => new Bulle(nom, MotsDuLivre.Phrase(dit));
            f.Section(l.DAbord.Nom, null, Consigne(l.DAbord.Nom, l.DAbord.Dit));
            f.Cartes(l.DAbord.Choix.ConvertAll(c => new Carte { Geste = new Geste(c.nom, c.valeur == "" ? "Cabinet/croix" : SignesDeLaVille.Usage(c.valeur), () => m.Consigner(ClientLivre.ServirDAbord(moi, ici, c.valeur), l.DAbord.Nom), new Bulle(c.nom, c.valeur == "" ? "Laisse chaque métier à ses gens." : "Servi avant les autres, avec ceux qui lui font sa matière.")).Tenu(c.valeur == l.DAbord.Voulu).Si(non), Etat = l.DAbord.Demain == c.valeur ? "dès demain" : null }));

            var r = l.Reserve; int rang = r.Choix.IndexOf(r.Voulu); string Dire(long jours) => jours == 0 ? "Aucune réserve" : TexteDuMonde.Jours(jours) + " de grain"; f.Section(r.Nom, null, Consigne(r.Nom, r.Dit));
            Case Regler(string nom, string icone, int vers) => Case.Bouton(new Geste(nom, icone, () => m.Consigner(ClientLivre.Garder(moi, ici, r.Choix[vers]), r.Nom), new Bulle(nom, vers >= 0 && vers < r.Choix.Count ? Dire(r.Choix[vers]) + "." : null)).Si(non ?? (vers < 0 ? "Il n'y en a pas." : vers >= r.Choix.Count ? "C'est la plus grande." : null)), 30, 16);
            f.Rangee(r.Nom, 30, Consigne(r.Nom, r.Dit).Ligne("Elle fait", MotsDuLivre.Peser(r.Kg)).Ligne("Au grenier", MotsDuLivre.Peser(l.Grenier.StockKg)), null, false, Case.Icone(SignesDeLaVille.GRENIER), Case.Libelle(Dire(r.Voulu)), Case.Valeur(r.Demain >= 0 ? "dès demain" : null, Ton.Sourd, 70, Pieces.PETIT), Regler(MOINS, "Cabinet/moins", rang - 1), Regler(PLUS, "Cabinet/plus", rang + 1));

            f.Section("Ce que les syndics font sans vous"); f.Cartes(l.Syndics.Choix.ConvertAll(c => { bool tenu = l.Syndics.Voulu.Contains(c.valeur); return new Carte { Geste = new Geste(c.nom, Soin(c.valeur), () => Confier(l, c.valeur), new Bulle(c.nom, MotsDuLivre.Phrase(c.dit))).Tenu(tenu).Si(non), Etat = tenu ? "confié" : "laissé", Ton = tenu ? Ton.Bon : Ton.Sourd }; }), 2);
            f.Section(MotsDuLivre.DeQui(v.Cite)); foreach (var g in MotsDuLivre.DesGestes(l, v.Cite)) f.Nouvelle(g.Cle, g.Icone, g.Libelle, g.Mesures[0], PagesDeLaVille.Dire(g), g.Lieux.Count > 0 ? () => m.Suivre(g.Cle, g.Lieux) : (Action)null); if (l.Gestes.Count == 0) f.Note("Rien encore.");
        }
        static string Soin(string soin) => soin == "ateliers" ? "Cabinet/forge" : soin == "maisons" ? SignesDeLaVille.LOGIS : soin == "ouvrages" ? SignesDeLaVille.MURS : soin == "secours" ? SignesDeLaVille.GRENIER : SignesDeLaVille.CONSIGNE;
        // Confie un soin de plus aux syndics, ou le leur retire. Deux clics de suite s'ajoutent : le second part de ce que le premier a demandé.
        void Confier(LivreLu l, string soin)
        {
            if (!ReferenceEquals(confieesSur, l)) { confieesSur = l; confiees = l.Syndics.Voulu; } var tenus = confiees; confiees = l.Syndics.Choix.Select(c => c.valeur).Where(x => tenus.Contains(x) != (x == soin)).ToList(); m.Consigner(ClientLivre.Confier(v.Cite.Joueur, v.Cite.CellId, confiees), "Soins des syndics");
        }

        // ---------- Les travaux ----------

        void LesTravaux(Feuille f)
        {
            var c = v.Cite; var s = v.Site; if (c == null || s == null) { f.Note(ATTENTE); return; } LeSol(f, c, s); f.Section("Grands ouvrages"); Carte Grand(string nom, string icone, string ouvrage, int etape, int toutes)
            {
                var ouvert = c.Chantiers.FirstOrDefault(x => x.Ouvrage == ouvrage); return new Carte { Geste = new Geste(nom, icone, () => m.Viser(ouvrage, -1), new Bulle(nom, ouvert != null ? "En chantier." : etape >= toutes ? "Il ne reste rien à y bâtir." : null)), Etat = Etape(etape, toutes), Part = ouvert == null ? (float?)null : (float)ouvert.Part };
            }
            f.Cartes(new[] { Grand(CHATEAU, SignesDeLaVille.CHATEAU, ClientCite.FORTERESSE, c.Forteresse, s.EtapesDeLaForteresse.Length), Grand(MURS, SignesDeLaVille.MURS, ClientCite.ENCEINTE, c.Enceinte, s.Enceintes.Count) }, 2);
            if (c.Degats.Count > 0)
            {
                f.Section("Murs abîmés"); foreach (var l in MotsDesTravaux.DesDegats(c, s)) f.Rangee(l.Libelle, new Bulle(l.Libelle, l.Note), () => m.Viser(ClientCite.REPARATION, -1), Case.Icone(l.Icone), Case.Libelle(l.Libelle), Case.Valeur(l.Mesures[0], l.Ton));
            }
            f.Section("En chantier", c.Chantiers.Count + c.Promis.Count > 0 ? "reste" : null); foreach (var x in c.Chantiers)
            {
                string nom = MotsDesTravaux.Nommer(x, c, s); bool arrete = x.Arret != null; var b = new Bulle(nom, arrete ? null : x.EtapeDite + ".").Ligne("Fait", MotsDuLivre.Centieme(x.Part)).Ligne("Au travail hier", TexteDuMonde.Nombre(x.Bras) + " bras").Non(arrete ? MotsDesTravaux.Arret(x.Arret) : null);
                f.Rangee(nom, b, () => m.Viser(x.Ouvrage, x.Lot), Case.Icone(SignesDeLaVille.Ouvrage(x.Ouvrage, x.Usage)), Case.Libelle(nom), Case.Valeur(arrete ? "arrêté" : TexteDuMonde.Jours(x.JoursRestants), arrete ? Ton.Mauvais : Ton.Sourd), Case.Avance((float)x.Part, arrete ? Ton.Mauvais : Ton.Normal));
            }
            foreach (var (ouvrage, lot) in c.Promis) { string nom = ouvrage == ClientCite.FORTERESSE ? CHATEAU : ouvrage == ClientCite.ENCEINTE ? MURS : ouvrage == ClientCite.REPARATION ? MotsDesTravaux.REPARATION : MAISON; f.Rangee(nom, new Bulle(nom, "Le chantier s'ouvre au jour suivant."), () => m.Viser(ouvrage, lot), Case.Icone(SignesDeLaVille.Ouvrage(ouvrage, null)), Case.Libelle(nom), Case.Valeur("dès demain", Ton.Sourd)); }
            if (c.Chantiers.Count == 0 && c.Promis.Count == 0) f.Note("Aucun chantier.");
        }

        // Ce que le joueur a choisi : ce que c'est, ce qu'il en ferait, l'ordre et ce qu'il coûte ; ou le chantier qui y est ouvert.
        void LaCible(Feuille f)
        {
            if (v.Cible == null || v.Cite == null || v.Site == null) { f.Note(ATTENTE); return; } Situer(f); if (v.Chantier != null) { LeChantier(f, v.Chantier); return; }
            if (v.Promis) { f.Ligne(SignesDeLaVille.JOURS, "Le chantier s'ouvre", "au jour suivant", Ton.Bon); if (v.Suspendu) f.Note("Le temps est arrêté."); return; } if (v.SansMain is string non) { f.Note(non); return; }
            if (v.Maison) LesUsages(f); LOrdre(f);
        }
        void Situer(Feuille f)
        {
            var (ouvrage, lot) = v.Cible.Value; var s = v.Site; var c = v.Cite;
            if (ouvrage == ClientCite.REPARATION) { f.Section("Murs abîmés"); if (c.Degats.Count == 0) f.Note("Les murs et les portes tiennent."); Ecrire(f, MotsDesTravaux.DesDegats(c, s), 64); return; }
            if (ouvrage != ClientCite.MAISON)
            {
                bool fort = ouvrage == ClientCite.FORTERESSE; int debout = fort ? c.Forteresse : c.Enceinte; var etapes = fort ? s.EtapesDeLaForteresse : s.Enceintes.Select(e => e.Nom).ToArray(); f.Section(fort ? s.NomDeLaForteresse : "Murs du bourg");
                for (int k = 0; k < etapes.Length; k++) { bool faite = k < debout, neuve = k == debout; f.Ligne(faite ? "AlertesEtOrdres/coche" : neuve ? SignesDeLaVille.CHANTIER : SignesDeLaVille.JOURS, etapes[k], faite ? "debout" : !neuve ? "plus tard" : v.Chantier != null ? "en chantier" : "à bâtir", faite ? Ton.Bon : neuve ? Ton.Normal : Ton.Sourd); }
                return;
            }
            var ici = s.Lots[lot]; var maison = v.MaisonSur(lot); var ruine = v.RuineSur(lot); string ou = MotsDesTravaux.Quartier(s, ici), place = "Place pour " + MotsDuLivre.Compter(ici.Foyers, "foyer", "foyers");
            if (ruine != null) f.Ligne(SignesDeLaVille.RUINE, "Brûlée " + MotsDesTravaux.IlYA(ruine.IlYAJours), ou, Ton.Sourd, new Bulle("Maison brûlée", place + ". Ses pierres resservent.")); else if (maison == null) f.Ligne(SignesDeLaVille.PARCELLE, place, ou, Ton.Sourd);
            else f.Ligne(SignesDeLaVille.LOGIS, maison.Usage == ClientCite.PUITS ? c.Usages[maison.Usage] : c.Niveaux[maison.Niveau - 1], ou, Ton.Sourd, new Bulle(MotsDesTravaux.Nommer(c, maison.Niveau, maison.Usage)).Ligne("Logement de", MotsDuLivre.Compter(maison.Foyers, "foyer", "foyers")));
        }

        void LesUsages(Feuille f)
        {
            var debout = v.MaisonSur(v.Cible.Value.lot); f.Section(debout == null ? "Y bâtir" : "En faire"); // un puits se creuse, il ne remplace pas une maison debout
            f.Cartes(v.Cite.Usages.Keys.OrderBy(u => (uint)Array.IndexOf(D_ABORD, u)).Where(u => u != ClientCite.PUITS || debout == null).Select(u => Usage(u, debout)).ToList(), 5);
        }
        // Un usage, et ce qu'on y fait ; si la ville en manque, la part des habitants pourvus.
        Carte Usage(string code, LotDuSite debout)
        {
            string nom = v.Cite.Usages[code]; var metier = v.Metiers?.Metiers.Find(q => q.Usage == code && q.Produit != null); var bien = metier == null ? null : v.Metiers.Biens.Find(x => x.Bien == metier.Produit); bool pourvus = bien != null && bien.Couverture >= 0, manque = pourvus && bien.Couverture < PLEIN; var b = new Bulle(nom, bien == null ? null : MotsDuLivre.Phrase(bien.Nom + " : " + bien.Dit));
            if (pourvus) b.Ligne("Habitants pourvus", MotsDuLivre.Centieme(bien.Couverture), manque ? Ton.Mauvais : Ton.Bon); if (metier != null) b.Ligne("Ouverts hier", TexteDuMonde.Nombre(metier.Ouverts) + " sur " + TexteDuMonde.Nombre(metier.Ateliers));
            return new Carte { Geste = new Geste(nom, SignesDeLaVille.Usage(code), () => m.Choisir(code), b).Tenu(code == v.Usage), Etat = debout?.Usage == code ? "actuel" : bien == null ? null : bien.Nom.ToLowerInvariant() + (manque ? " " + MotsDuLivre.Centieme(bien.Couverture) : ""), Court = manque ? MotsDuLivre.Centieme(bien.Couverture) : null, Ton = manque && debout?.Usage != code ? Ton.Mauvais : Ton.Sourd };
        }
        const double PLEIN = .995;

        // Le nom entier de l'ordre : « Bâtir une forge », « Agrandir le château ».
        public string Intitule()
        {
            string ordre = v.NomDeLOrdre; if (ordre == MotsDesTravaux.REPARER) return ordre + " les murs"; if (ordre == MotsDesTravaux.AGRANDIR) return ordre + (Forteresse ? " le château" : " les murs"); if (ordre == MotsDesTravaux.AMELIORER) return ordre + " la maison"; return ordre + (AU_FEMININ.Contains(v.Usage) ? " une " : " un ") + v.Cite.Usages[v.Usage].ToLowerInvariant();
        }
        // L'ordre, sa durée et son grain sur le bouton ; le refus du monde, en clair ; puis ce qu'il coûte, ce qu'il change, ce qu'un atelier y ferait. Pendant que le monde chiffre un autre usage, les lignes d'avant tiennent leur place, sans leurs nombres.
        void LOrdre(Feuille f)
        {
            if (v.Cible.Value.ouvrage == ClientCite.REPARATION ? v.Cite.Degats.Count == 0 : !v.Maison && (Forteresse ? v.Cite.Forteresse >= v.Site.EtapesDeLaForteresse.Length : v.Cite.Enceinte >= v.Site.Enceintes.Count)) return;
            var d = v.Devis; bool pret = d != null && (!v.Maison || d.Usage == null || d.Usage == v.Usage); string refus = v.EnChemin ? "Un ordre est en chemin." : !pret ? v.SansDevis == null ? ATTENTE : TexteDuMonde.Absence(v.SansDevis) : MotsDesTravaux.Refus(d.Refus), nom = Intitule(), ordre = v.NomDeLOrdre;
            string icone = ordre == MotsDesTravaux.AMELIORER ? "Cabinet/ameliorer" : ordre == MotsDesTravaux.AGRANDIR || ordre == MotsDesTravaux.REPARER ? SignesDeLaVille.Ouvrage(v.Cible.Value.ouvrage, null) : ordre == MotsDesTravaux.BATIR || ordre == MotsDesTravaux.RELEVER ? "Cabinet/construire" : SignesDeLaVille.Usage(v.Usage); bool chiffre = pret && d.Chiffre;
            f.Espace(4); f.Choix(new Geste(ordre, icone, m.Ordonner, new Bulle(nom, chiffre ? MotsDuLivre.Phrase(d.Dit) : null)).Avec(nom).Si(refus).Grave(), chiffre ? new[] { Case.Icone(SignesDeLaVille.JOURS, 16), Case.Valeur(TexteDuMonde.Jours(d.Jours)), Case.Icone(SignesDeLaVille.GRAIN, 16), Case.Valeur(TexteDuMonde.Masse(d.GrainKg)) } : new Case[0]);
            if (refus != null && (pret || v.SansDevis != null) && !v.EnChemin) f.Note(refus, Ton.Mauvais); if (pret && !d.Chiffre) return; if (pret) dernier = d; else if (dernier == null) return; IEnumerable<LigneDite> Taire(List<LigneDite> lignes) => pret ? lignes : lignes.Select(l => new LigneDite { Icone = l.Icone, Libelle = l.Libelle, Mesures = l.Mesures.Select(x => "…").ToArray() });
            f.Section("Coût"); Ecrire(f, Taire(MotsDesTravaux.DuCout(dernier, v.Cite)), -1); if (dernier.Effets.Count > 0) { f.Section("Ce que la ville y gagne"); Ecrire(f, Taire(MotsDesTravaux.DesEffets(dernier.Effets)), -1); } if (dernier.Atelier != null) { f.Section("L'atelier"); Ecrire(f, Taire(MotsDesTravaux.DeLAtelier(dernier.Atelier)), -1); }
        }

        void LeChantier(Feuille f, ChantierLu c)
        {
            bool arrete = c.Arret != null; f.Espace(6); f.Mesure("Avancement", SignesDeLaVille.CHANTIER, MotsDuLivre.Centieme(c.Part), c.Amenagement ? "on en refait le dedans" : c.EtapeDite, Ton.Sourd, (float)c.Part); if (arrete) f.Note(MotsDesTravaux.Arret(c.Arret), Ton.Mauvais); Ecrire(f, MotsDesTravaux.DuReste(c), -1);
            f.Section("Étapes"); Ecrire(f, MotsDesTravaux.DesEtapes(c), 50); var livre = MotsDesTravaux.DesLivraisons(c); if (livre.Count > 0) { f.Section("Matériaux"); Ecrire(f, livre, 70); }
        }

        // ---------- Les habitants et la place ----------

        void LesHabitants(Feuille f)
        {
            if (v.Cible == null) return; int lot = v.Cible.Value.lot; if (v.Metiers == null) { f.Note(ATTENTE); return; } var foyers = v.Foyers(lot); int tous = foyers?.Sum(x => x.foyers) ?? 0; if (tous == 0) { f.Note("Personne n'y loge encore."); return; }
            var (n, h) = MotsDesGens.Compter(tous, v.Metiers); f.Mesure(HABITANTS, SignesDeLaVille.HABITANTS, h, n); f.Section("Foyers"); Ecrire(f, MotsDesGens.DUneMaison(lot, foyers, v.Metiers, v.Cite), -1);
            var dehors = v.Dehors(lot); if (dehors.Count == 0) return; f.Section("Dehors à cette heure", TexteDuMonde.Nombre(dehors.Count)); foreach (var (p, dit) in dehors) { string nom = MotsDesGens.Nommer(p, v.Metiers); f.Rangee(nom, new Bulle(nom, dit + ".\nLe suit dans la rue."), () => m.Passant(p.Cle), Case.Icone(MotsDesGens.Signe(p.metier, v.Metiers)), Case.Libelle(nom), Case.Valeur(dit, Ton.Sourd)); }
        }
        void LePassant(Feuille f)
        {
            if (v.Metiers == null || v.Passant == null) { f.Note(ATTENTE); return; } var (p, dit) = v.Suivi(v.Passant.Value); if (p == null) { f.Note("On l'a perdu de vue."); return; } Ecrire(f, MotsDesGens.DUnPassant(p, dit, v.Metiers, v.Site, v.Cite), -1);
        }

        // Ce que vaut l'endroit : tel qu'il est, d'après le plan, et ce qu'il deviendrait quand le monde a chiffré des travaux, mot contre mot ; d'une parcelle, ce qu'il vaudrait une fois bâti.
        void Place(Feuille f)
        {
            if (v.Cible == null) return; var q = v.Plan; MaisonJugee ici = null; bool debout = q != null && q.Maisons.TryGetValue(v.Cible.Value.lot, out ici); var e = v.Devis?.Endroit; if (!debout && e == null) { f.Note(ATTENTE); return; }
            void Mot(string quoi, string vue, string mesure, params (int classe, string mot, Ton ton)[] mots) => f.Rangee(quoi, mesure == null ? null : new Bulle(quoi, MotsDuLivre.Phrase(mesure)), null, new[] { Case.Icone(SignesDeLaVille.Vue(vue)), Case.Libelle(quoi) }.Concat(mots.SelectMany(x => new[] { Case.Valeur(x.mot, x.ton, 104), Case.Icone(SignesDeLaVille.PASTILLE, teinte: SocleInterface.TeintesDuPlan[x.classe]) })).ToArray());
            if (debout)
            {
                f.Section("Aujourd'hui", e == null ? null : "après les travaux"); for (int k = 0; k < q.Vues.Count; k++)
                {
                    var x = q.Vues[k]; int la = ici.Classes[k]; string mesure = MotsDuPlan.Mesurer(x.Vue, ici.Mesures[k], q.Ans); var apres = e?.Vues.Find(n => n.Vue == x.Vue); if (apres == null) Mot(x.Nom, x.Vue, mesure, (la, x.Mots[la], Ton.Normal)); else Mot(x.Nom, x.Vue, mesure, (la, x.Mots[la], Ton.Sourd), (apres.Classe, apres.Mot, apres.Classe > la ? Ton.Mauvais : apres.Classe < la ? Ton.Bon : Ton.Normal));
                }
            }
            else { f.Section("Une fois les travaux finis"); foreach (var (classe, quoi, mot) in MotsDuPlan.DeLEndroit(e)) Mot(quoi, e.Vues.Find(x => x.Nom == quoi)?.Vue ?? ClientQuartiers.EAU, null, (classe, mot, Ton.Normal)); }
            if (e != null) foreach (string dit in MotsDuPlan.DireLEndroit(e, !debout).Split('\n')) f.Note(dit, Ton.Normal);
        }

        // ---------- Sous la souris ----------

        // Ce que montre la souris dans la ville, sans clic : qui passe et ce qu'il fait ; une maison, ses foyers et ce qui s'y est fait hier ; une place libre, une ruine, un chantier et ce qu'il lui reste ; le nom d'un
        // bâtiment de tous. `vue` : celle du plan ouvert, qui dit alors son mot de cette maison. Nulle tant que le monde n'en a rien servi.
        public Bulle SousLaSouris(Dessous vu, string vue = null)
        {
            var c = v.Cite; var s = v.Site; if (c == null || s == null) return null; if (vu.Passant is long cle) { var (p, fait) = v.Suivi(cle); return p == null || v.Metiers == null ? null : new Bulle(MotsDesGens.Nommer(p, v.Metiers), fait); }
            if (vu.Commun != null) return v.Metiers == null ? new Bulle(vu.Commun) : MotsDesGens.Hier(new Bulle(vu.Commun), -1, vu.Commun, v.Metiers); if (vu.Cible == null) return null; var (ouvrage, lot) = vu.Cible.Value; if (vue != null) return DuPlan(lot, vue);
            var chantier = c.Chantiers.FirstOrDefault(x => (x.Ouvrage, x.Lot) == (ouvrage, lot)); var maison = ouvrage == ClientCite.MAISON ? v.MaisonSur(lot) : null; var ruine = ouvrage == ClientCite.MAISON ? v.RuineSur(lot) : null; Bulle b;
            if (ouvrage != ClientCite.MAISON)
            {
                bool fort = ouvrage == ClientCite.FORTERESSE; int debout = fort ? c.Forteresse : c.Enceinte; b = fort ? new Bulle(s.NomDeLaForteresse, debout > 0 ? s.EtapesDeLaForteresse[debout - 1] + "." : null) : new Bulle(debout > 0 ? s.Enceintes[debout - 1].Nom : MURS); if (chantier != null) b.Ligne(MotsDesTravaux.Nommer(chantier, c, s));
            }
            else if (chantier != null) b = new Bulle(MotsDesTravaux.Nommer(chantier, c, s), chantier.Amenagement ? "On en refait le dedans." : MotsDuLivre.Phrase(chantier.EtapeDite));
            else if (maison != null)
            {
                b = new Bulle(MotsDesTravaux.Nommer(c, maison.Niveau, maison.Usage)); int foyers = v.Foyers(lot)?.Sum(x => x.foyers) ?? 0; long malades = v.Metiers?.Logis.Find(q => q.Lot == lot)?.Malades ?? 0; if (foyers > 0) b.Ligne("Foyers", TexteDuMonde.Nombre(foyers));
                if (malades > 0) b.Ligne("Au lit, de fièvre", TexteDuMonde.Nombre(malades), Ton.Mauvais); if (v.Metiers != null) MotsDesGens.Hier(b, lot, null, v.Metiers);
            }
            else b = new Bulle(ruine != null ? "Maison brûlée" : "Parcelle libre", ruine != null ? "Brûlée " + MotsDesTravaux.IlYA(ruine.IlYAJours) + "." : null).Ligne("Place pour", MotsDuLivre.Compter(s.Lots[lot].Foyers, "foyer", "foyers"));
            if (chantier != null) b.Ligne("Avancement", MotsDuLivre.Centieme(chantier.Part)).Ligne("Reste", TexteDuMonde.Jours(chantier.JoursRestants)).Non(chantier.Arret == null ? null : MotsDesTravaux.Arret(chantier.Arret)); else if (c.Promis.Contains((ouvrage, lot))) b.Ligne("Le chantier s'ouvre", "au jour suivant", Ton.Bon); return b;
        }
        Bulle DuPlan(int lot, string vue)
        {
            var q = v.Plan; int k = q == null ? -1 : q.Vues.FindIndex(x => x.Vue == vue); if (k < 0 || !q.Maisons.TryGetValue(lot, out var ici)) return null; int mot = ici.Classes[k]; var maison = v.MaisonSur(lot);
            return new Bulle(maison == null ? MAISON : v.Cite.Usages[maison.Usage], MotsDuLivre.Phrase(MotsDuPlan.Mesurer(vue, ici.Mesures[k], q.Ans))).Ligne(q.Vues[k].Nom, q.Vues[k].Mots[mot], TONS_DU_PLAN[mot]);
        }
        static readonly Ton[] TONS_DU_PLAN = { Ton.Bon, Ton.Normal, Ton.Attention, Ton.Mauvais }; // du meilleur mot au pire
    }
}
