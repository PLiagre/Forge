using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Pont;

namespace Forge.Interface
{
    // La paix qu'on propose à un pays en guerre : ce qu'on en reçoit, ce qu'on lui cède, la trêve, et ce que lui en pense, raison par raison, tel que le monde le
    // pèse à chaque changement. Une terre s'ajoute d'un clic dans la liste ou sur la carte. Rien ne part avant « Proposer ».
    public sealed class PageDePaix
    {
        public const string NOM = "Paix", PROPOSER = "Proposer cette paix", BLANCHE = "Paix blanche", HOMMAGE = "Hommage"; public const double PERIODE_S = 2;
        readonly EtatDuPays e; readonly MainDuJoueur m; readonly Func<string, string, TermesDePaix, Lecture<DevisDePaix>> lire;
        Task<(string adverse, int numero, Lecture<DevisDePaix> lue)> vol; double prochaine; int numero, demande = -1; string absence;
        public readonly Page Page;

        // Le pays à qui la paix se propose, les termes que le joueur compose, et ce que le monde en dit.
        public string Adverse { get; private set; } public TermesDePaix Termes { get; private set; } public DevisDePaix Devis { get; private set; }
        public bool EnVol => vol != null;
        // Change avec les terres choisies : la carte les éclaire.
        public IEnumerable<long> Terres => Termes == null ? Enumerable.Empty<long>() : Termes.Recoit.Terres.Concat(Termes.Donne.Terres).Select(c => (long)c);

        public PageDePaix(EtatDuPays etat, MainDuJoueur main, Func<string, string, TermesDePaix, Lecture<DevisDePaix>> lire)
        {
            e = etat; m = main; this.lire = lire; Page = new Page(NOM, "AlertesEtOrdres/paix", null, new Onglet("Termes", "AlertesEtOrdres/paix", Resume), new Onglet("Vous recevez", "Cabinet/recevoir", f => Cote(f, true)), new Onglet("Vous cédez", "Cabinet/ceder", f => Cote(f, false))) { Titre = () => "Paix : " + (e.NomDe(Adverse) ?? "") };
        }
        public static Func<string, string, TermesDePaix, Lecture<DevisDePaix>> Locale(int port) => (maison, cible, termes) => { using (var c = new ClientAffaires(port, TimeSpan.FromSeconds(10))) return c.LireLaPaix(maison, cible, termes); };

        public void Ouvrir(string adverse) { if (Adverse != adverse) { Adverse = adverse; Termes = null; Devis = null; absence = null; } numero++; }

        // À chaque image où la page se montre. Rend vrai si ce qui se montre a changé.
        public bool Pas(double maintenant)
        {
            bool change = false; if (vol != null && vol.IsCompleted)
            {
                var fini = vol; vol = null; if (fini.IsFaulted) absence = fini.Exception.GetBaseException().Message; else if (fini.Result.adverse == Adverse) { var lue = fini.Result.lue; absence = lue.Presente ? null : lue.Absence; if (lue.Presente) { Devis = lue.Donnees; if (Termes == null) Termes = new TermesDePaix { TreveAnnees = Devis.TreveAnnees }; } } change = true;
            }
            if (vol != null || Adverse == null || e.Maison == null || lire == null || numero == demande && maintenant < prochaine) return change; demande = numero; prochaine = maintenant + PERIODE_S; string maison = e.Maison, adverse = Adverse; int n = numero;
            var termes = Termes == null ? null : new TermesDePaix { TreveAnnees = Termes.TreveAnnees, Donne = Copie(Termes.Donne), Recoit = Copie(Termes.Recoit) }; vol = Task.Run(() => (adverse, n, lire(maison, adverse, termes))); return change;
        }
        static PartDePaix Copie(PartDePaix p) => new PartDePaix { Terres = p.Terres.ToList(), GrainKg = p.GrainKg, Hommage = p.Hommage };
        void Changer() { numero++; m.Recrire(); }

        // Une terre d'un des deux pays entre dans la paix ou en sort ; rend faux si elle ne peut pas s'y mettre.
        public bool Basculer(long cellule)
        {
            if (Termes == null || Devis == null) return false; var part = Devis.SesTerres.Any(t => t.CellId == cellule) ? Termes.Recoit : Devis.MesTerres.Any(t => t.CellId == cellule) ? Termes.Donne : null; if (part == null) return false;
            if (!part.Terres.Remove((int)cellule)) part.Terres.Add((int)cellule); Changer(); return true;
        }

        bool Absente(Feuille f) { if (Devis != null && Termes != null) return false; f.Note(absence == null ? MotsDuPays.EN_LECTURE : "Le monde ne dit rien de cette paix."); return true; }

        void Resume(Feuille f)
        {
            if (Absente(f)) return; var d = Devis; string nom = e.NomDe(Adverse), refus = MotsDuPays.Raison(d.Refus, e.Maison); bool oui = d.Accepte == true; f.Section("Termes");
            string recu = MotsDuPays.Cede(e, Termes.Recoit, Adverse), cede = MotsDuPays.Cede(e, Termes.Donne, e.Maison);
            f.Ligne("Cabinet/recevoir", "Vous recevez", recu, Termes.Recoit.Vide ? Ton.Sourd : Ton.Bon, new Bulle("Vous recevez", MotsDuPays.Phrase(recu)), () => m.Onglet(1)); f.Ligne("Cabinet/ceder", "Vous cédez", cede, Termes.Donne.Vide ? Ton.Sourd : Ton.Mauvais, new Bulle("Vous cédez", MotsDuPays.Phrase(cede)), () => m.Onglet(2));
            f.Quantite("Trêve", "AlertesEtOrdres/sablier", Termes.TreveAnnees, d.TreveMaximum, v => Ans(Math.Max(d.TreveMinimum, (long)v)), v => { Termes.TreveAnnees = Math.Max(d.TreveMinimum, (long)v); Changer(); }, new Bulle("Trêve", "Aucune guerre entre vous pendant ces années."));
            f.Section("Leur avis", "poids"); if (d.Accepte == null) f.Note(refus ?? MotsDuPays.EN_LECTURE, refus == null ? Ton.Sourd : Ton.Mauvais);
            else { f.Mesure("Avis", oui ? "AlertesEtOrdres/coche" : "Cabinet/croix", oui ? "Accepterait" : "Refuserait", Points(d.Total), oui ? Ton.Bon : Ton.Mauvais); foreach (var r in d.Raisons.OrderByDescending(r => Math.Abs(r.Points))) f.Rangee(r.Texte, new Bulle(null, r.Texte), null, Case.Libelle(r.Texte.TrimEnd('.'), Ton.Normal, 13), Case.Valeur(Points(r.Points), Math.Round(r.Points) == 0 ? Ton.Sourd : r.Points > 0 ? Ton.Bon : Ton.Mauvais)); }
            var bulle = new Bulle(PROPOSER).Ligne("À", nom); if (d.Accepte != null) bulle.Ligne("Aujourd'hui", oui ? "accepterait" : "refuserait", oui ? Ton.Bon : Ton.Mauvais); bool vide = Termes.Recoit.Vide && Termes.Donne.Vide;
            f.Gestes(new Geste(PROPOSER, "AlertesEtOrdres/paix", () => m.Ordonner(IntentionsDuPays.ProposerLaPaix(e.Maison, Adverse, Termes), "Paix proposée", () => numero++), bulle).Avec("Proposer").Si(refus).Grave(oui), new Geste(BLANCHE, "Cabinet/croix", () => { Termes = new TermesDePaix { TreveAnnees = Termes.TreveAnnees }; Changer(); }, "Personne ne cède rien.").Si(vide ? "Personne ne cède rien." : null));
        }
        static string Points(double p) => MotsDuPays.Signe(Math.Round(p, MidpointRounding.AwayFromZero));
        static string Ans(long n) => TexteDuMonde.Nombre(n) + (n > 1 ? " ans" : " an");

        void Cote(Feuille f, bool recoit)
        {
            if (Absente(f)) return; var part = recoit ? Termes.Recoit : Termes.Donne; var autre = recoit ? Termes.Donne : Termes.Recoit; double libre = recoit ? Devis.SonGrainKg : Devis.MonGrainKg; string nom = e.NomDe(Adverse);
            // Le grain ne va que dans un sens, et l'hommage aussi : en mettre d'un côté l'ôte de l'autre.
            f.Section("Grain"); f.Quantite("Grain", "BarreDuPays/grain", (float)part.GrainKg, (float)Math.Floor(libre), v => MotsDuPays.Masse(v), v => { part.GrainKg = Feuille.Pas(v, (float)Math.Floor(libre)); if (part.GrainKg > 0) autre.GrainKg = 0; Changer(); }, new Bulle("Grain").Ligne(recoit ? "Versé par" : "Versé à", nom).Ligne("Au grenier", MotsDuPays.Masse(libre)));
            f.Section(HOMMAGE); f.Rangee(HOMMAGE, new Bulle(HOMMAGE).Ligne("Suzerain", recoit ? "vous" : nom).Ligne("Vassal", recoit ? nom : "vous"), () => { part.Hommage = !part.Hommage; if (part.Hommage) autre.Hommage = false; Changer(); }, Case.Icone("Cabinet/couronne"), Case.Libelle(recoit ? "Son hommage" : "Votre hommage"), Coche(part.Hommage));
            var terres = recoit ? Devis.SesTerres : Devis.MesTerres; f.Section("Terres", "habitants", new Bulle("Terres", "Un clic ici ou sur la carte ajoute une terre, ou la retire.")); foreach (var t in terres.OrderByDescending(t => t.Habitants)) { bool prise = part.Terres.Contains((int)t.CellId); string lieu = e.NomDeLaPart(t.CellId, recoit ? Adverse : e.Maison); long cellule = t.CellId; f.Rangee(lieu, Pieces.LIGNE, new Bulle(lieu).Ligne("Habitants du pays", TexteDuMonde.Nombre(t.Habitants)), () => Basculer(cellule), prise, Case.Icone("Cabinet/bourg"), Case.Libelle(lieu), Case.Valeur(TexteDuMonde.Nombre(t.Habitants), Ton.Sourd), Coche(prise)); }
            if (terres.Count == 0) f.Note("Aucune terre à céder.");
        }
        static Case Coche(bool prise) => prise ? Case.Icone("AlertesEtOrdres/coche", 16) : Case.Icone("Cabinet/plus", 16, SocleInterface.Couleur("sourd"));
    }
}
