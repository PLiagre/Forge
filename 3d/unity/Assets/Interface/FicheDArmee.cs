using System;
using System.Linq;
using System.Threading.Tasks;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Ce que le monde dit de la marche d'une armée vers une terre. Une demande à la fois, hors du fil principal ; la dernière terre demandée l'emporte. Un jour neuf la
    // redemande sans effacer ce qui se lit.
    public sealed class DevisDeMarche
    {
        const string MUET = "Le monde ne dit rien de cette route.";
        readonly Func<string, long, Lecture<OrdresDeGuerre>> lire; (string maison, long armee, long cellule, long jour)? voulue, partie; Task<Lecture<OrdresDeGuerre>> vol;
        public DevisDeMarche(Func<string, long, Lecture<OrdresDeGuerre>> lire) { this.lire = lire; }

        // La terre demandée, la marche que le monde en dit, ou pourquoi il n'en dit rien ; les deux nulles tant qu'il n'a pas répondu.
        public long? Cellule => voulue?.cellule; public MarcheLue Marche { get; private set; } public string Absence { get; private set; }
        public bool EnVol => vol != null;
        // Change avec la demande et avec la réponse.
        public int Version { get; private set; }

        static bool Meme((string maison, long armee, long cellule, long jour)? a, (string maison, long armee, long cellule, long jour)? b) => a != null && b != null && (a.Value.maison, a.Value.armee, a.Value.cellule) == (b.Value.maison, b.Value.armee, b.Value.cellule);
        public void Demander(string maison, long armee, long cellule, long jour)
        {
            (string, long, long, long)? neuve = (maison, armee, cellule, jour); if (maison == null || voulue.Equals(neuve)) return; bool meme = Meme(voulue, neuve); voulue = neuve; if (!meme) { Marche = null; Absence = null; Version++; } Partir();
        }
        public void Oublier() { if (voulue == null) return; voulue = null; Marche = null; Absence = null; Version++; }
        void Partir() { if (vol != null || voulue == null || lire == null) return; partie = voulue; var (maison, _, cellule, _) = voulue.Value; vol = Task.Run(() => lire(maison, cellule)); }
        // Ramasse la réponse, du fil principal.
        public void Pas()
        {
            if (vol == null || !vol.IsCompleted) return; var lue = vol.IsFaulted ? null : vol.Result; vol = null;
            if (Meme(partie, voulue)) { long armee = partie.Value.armee; Marche = lue != null && lue.Presente ? lue.Donnees.Armees.FirstOrDefault(a => a.Identifiant == armee)?.Marche : null; Absence = Marche == null ? MUET : null; Version++; }
            if (!partie.Equals(voulue)) Partir();
        }
    }

    // En bas au milieu, ou à côté du volet sur un écran étroit, l'armée que le joueur tient : ses hommes, ses vivres, ses ordres, et où elle va. Une terre désignée, d'un clic droit ou
    // après « Marcher », donne l'ordre dès que le monde en a dit la route ; quand les vivres n'y suffisent pas, l'ordre attend l'accord du joueur. Le dernier ordre du jour remplace le
    // précédent : tant que le jour n'est pas passé, on se ravise en désignant une autre terre. Devant une place, la fiche dit ce qui la défend et ce que l'armée bâtit, et porte
    // l'ordre de donner l'assaut. L'armée perdue ou renvoyée, elle se ferme.
    public sealed class FicheDArmee
    {
        public const string NOM = "Armée choisie", MARCHER = "Marcher", ASSIEGER = "Assiéger", MENER = "Prendre la tête de l'armée", RENTRER = "Quitter l'armée", RENVOYER = "Renvoyer", CENTRER = "Centrer la carte", CONFIRMER = "Marcher sans assez de vivres", RENONCER = "Renoncer à la marche", ROUTE = "Route", DEMAIN = "part demain", DONNER_L_ASSAUT = "Donner l'assaut", AVIS = "Avis du capitaine", OUVRAGE = "Prochain ouvrage", VOIR_LA_BATAILLE = "Voir la bataille";
        // Le temps que la souris se pose sur une terre avant que sa route se demande.
        public const double POSE_S = .12; public const float LARGEUR = 560, BAS = 10; const float MARGE = 10, PAGE = LARGEUR - 2 * MARGE, TROIS_MOIS = 90, ECART = 8;

        public readonly RectTransform Cadre; readonly Feuille feuille; readonly PiecesDeProvince.RangeeDeChiffres duSiege; readonly Text titre; readonly RawImage icone; readonly EtatDuPays e; readonly MainDuJoueur m; readonly RectTransform toile; readonly DevisDeMarche devis, apercu;
        float large = -1; int version = -1, versionDuDevis = -1; bool aRecrire, aDonner, donnee; long jourDeLOrdre; string iconeMontree; long? posee; double depuis;

        // L'armée tenue ; si le prochain clic sur la carte désigne une terre ; la terre désignée, tant que le monde n'a pas repris l'ordre.
        public long? Choisie { get; private set; } public bool EnVisee { get; private set; } public long? Visee { get; private set; }
        // Où l'armée partira : la terre désignée, sinon celle de l'ordre du jour. Et la route que le monde en dit, que la carte trace à l'or : une armée déjà en marche a la sienne.
        public long? Vers => Visee ?? Tenue?.Ordre?.Destination?.CellId; public MarcheLue Marche => devis.Marche;
        public bool LectureEnVol => devis.EnVol || apercu.EnVol;

        // `lire` : le devis des ordres d'une maison, une terre visée.
        public FicheDArmee(Transform toile, EtatDuPays etat, MainDuJoueur main, Func<string, long, Lecture<OrdresDeGuerre>> lire)
        {
            e = etat; m = main; devis = new DevisDeMarche(lire); apercu = new DevisDeMarche(lire); this.toile = (RectTransform)toile; Cadre = Pieces.Panneau(toile, NOM, Pieces.BAS_MILIEU, 0, BAS, LARGEUR, 100); var tete = Pieces.Entete(Cadre, "BarreDuPays/hommes", "", () => Choisir(null), "Lâche cette armée."); titre = tete.titre; icone = tete.icone;
            feuille = new Feuille(SocleInterface.Cadre(Cadre, "Page", MARGE, Pieces.ENTETE + 2, PAGE, 0), PAGE); duSiege = new PiecesDeProvince.RangeeDeChiffres(feuille.Cadre, PAGE); Cadre.gameObject.SetActive(false);
        }

        // La bataille qui attend cette armée ; nulle, aucune.
        EngagementLu EnBataille(OrdresDUneArmee a) => e.Batailles.FirstOrDefault(b => b.Retient && e.MonCamp(b)?.Armees.Contains(a.Identifiant) == true);
        OrdresDUneArmee Tenue => Choisie == null ? null : e.Ordres?.Armees.FirstOrDefault(a => a.Identifiant == Choisie);
        // Les vivres emportés finissent avant la marche.
        bool Courts(OrdresDUneArmee a, MarcheLue marche) => PagesDuPays.JoursDeVivres(e, a) < marche.Jours;

        public void Choisir(long? armee) { if (Choisie == armee) return; Choisie = armee; Renoncer(); Cadre.gameObject.SetActive(armee != null); }
        // Oublie la terre désignée ; un ordre que le monde a déjà pris reste donné.
        public void Renoncer() { Visee = null; EnVisee = aDonner = donnee = false; aRecrire = true; }
        // La terre où l'armée tenue ira. Le monde en dit d'abord la route ; l'ordre part ensuite de lui-même, sauf refus ou vivres trop courts.
        public void Viser(long cellule) { if (Tenue == null) return; Visee = cellule; EnVisee = donnee = false; aDonner = true; aRecrire = true; Suivre(); }
        void Suivre() { if (Vers is long but && Choisie is long armee) devis.Demander(e.Maison, armee, but, e.Tick); else devis.Oublier(); }
        void Donner(long armee, long but) => m.Ordonner(IntentionsDeGuerre.Marcher(e.Maison, armee, but), "Marche vers " + e.NomDuLieu(but), () => { if (Choisie == armee && Visee == but) { donnee = true; jourDeLOrdre = e.Tick; aRecrire = true; } });
        // La marche désignée part quand même ; rend vrai si elle est partie.
        public bool Confirmer() { if (!(Visee is long but) || !(Choisie is long armee) || donnee || Marche == null || Marche.Refus != null) return false; aDonner = false; Donner(armee, but); return true; }

        // La marche jusqu'à la terre sous la souris, demandée quand elle s'y pose : l'infobulle de la terre la dit avant qu'on donne l'ordre (`Completer`).
        public void Apercevoir(long? cellule, double maintenant)
        {
            apercu.Pas(); if (cellule != posee) { posee = cellule; depuis = maintenant; } var a = Tenue; if (a == null || cellule == null || cellule == a.CellId) { apercu.Oublier(); return; }
            if (maintenant - depuis >= POSE_S) apercu.Demander(e.Maison, a.Identifiant, cellule.Value, e.Tick); else if (apercu.Cellule != cellule) apercu.Oublier();
        }
        public int VersionDeLApercu => apercu.Version;
        public void Completer(Bulle b, long cellule)
        {
            var a = Tenue; if (a == null || apercu.Cellule != cellule || !(apercu.Marche is MarcheLue marche)) return; if (marche.Refus != null) { b.Non(MotsDuPays.Raison(marche.Refus, e.Maison)); return; }
            bool courts = Courts(a, marche); b.Ligne("Marche", TexteDuMonde.Jours(marche.Jours), courts ? Ton.Mauvais : Ton.Normal); if (courts) b.Ligne("Vivres pour", MotsDuPays.Duree(PagesDuPays.JoursDeVivres(e, a)), Ton.Mauvais);
        }

        // Au milieu de l'écran, sauf s'il est trop étroit : la fiche se range alors à droite du volet, au-dessus de la rangée des modes.
        void Placer() { large = toile.rect.width; float x = Volet.X + Volet.LARGEUR + ECART + (LARGEUR - large) / 2; Cadre.anchoredPosition = x > 0 ? new Vector2(x, 2 * LegendeDeCarte.BORD + Pieces.BOUTON) : new Vector2(0, BAS); }

        // À chaque image.
        public void Afficher()
        {
            if (toile.rect.width != large) Placer(); devis.Pas(); if (Choisie == null) { devis.Oublier(); return; } var a = Tenue; if (a == null) { if (e.Ordres != null) Choisir(null); return; }
            // L'ordre accepté se lit chez le monde dès qu'il l'a repris : la terre désignée lui laisse la place.
            if (donnee && (a.Ordre?.Destination?.CellId == Visee || a.Destination?.CellId == Visee || e.Tick > jourDeLOrdre)) { Visee = null; donnee = false; aRecrire = true; }
            Suivre();
            if (aDonner && Marche != null) { if (Marche.Refus != null || Courts(a, Marche)) aDonner = false; else if (m.Depot == null || !m.Depot.EnVol) { aDonner = false; Donner(a.Identifiant, Visee.Value); } }
            if (version == e.Version && versionDuDevis == devis.Version && !aRecrire) return; version = e.Version; versionDuDevis = devis.Version; aRecrire = false;
            string signe = PagesDuPays.IconeDArmee(a); if (signe != iconeMontree) { iconeMontree = signe; icone.texture = SocleInterface.Planche(signe); } Pieces.Couper(titre, PagesDuPays.NomDArmee(e, a), LARGEUR - 96); Ecrire(a);
        }

        void Ecrire(OrdresDUneArmee a)
        {
            var f = feuille; f.Commencer(); double? jours = PagesDuPays.JoursDeVivres(e, a); var ton = e.Alertes != null && e.Alertes.Alertes.Any(x => x.Sorte == "vivres" && x.Cas.Any(c => c.Armee == a.Identifiant)) ? Ton.Mauvais : Ton.Normal; const float LARGE = 46, COTE = 28; string ordre = a.Ordre?.Type;
            var marcher = new Geste(MARCHER, "AlertesEtOrdres/marche", () => { bool viser = !EnVisee; Renoncer(); EnVisee = viser; }, new Bulle(MARCHER, "Vers une terre de la carte.", "Clic droit")).Tenu(EnVisee || Vers != null || a.Destination != null && ordre == null); long id = a.Identifiant, ici = a.CellId; string lieu = e.NomDuLieu(ici, a.Rang);
            var assieger = new Geste(ASSIEGER, "AlertesEtOrdres/siege", () => { Renoncer(); m.Ordonner(IntentionsDeGuerre.Assieger(e.Maison, id), "Siège " + DossierTerritoire.De(lieu)); }, new Bulle("Assiéger " + lieu)).Si(MotsDuPays.Raison(a.RefusDuSiege, e.Maison)).Tenu(ordre == OrdreDuJour.ASSIEGER || a.Siege != null && (ordre == null || ordre == OrdreDuJour.DONNER_L_ASSAUT));
            // Mener n'est pas un ordre du jour : le chef prend la tête d'une armée au camp comme d'une armée qui part, et la terre désignée le reste.
            var tete = a.Tete; bool menee = tete.Menee; string quoi = menee ? RENTRER : MENER; var dite = menee ? tete.Rentrer : tete.Mener;
            var chef = new Geste(quoi, MotsDeLaGuerre.CAPITAINE, () => m.Ordonner(IntentionsDeGuerre.Mener(e.Maison, id, !menee), quoi), dite == null ? new Bulle(quoi) : DessinServi.De(dite)).Si(menee ? null : MotsDuPays.Raison(tete.RefusDeMener, e.Maison)).Tenu(menee);
            var rendus = new Bulle(RENVOYER).Ligne("Hommes rendus", TexteDuMonde.Nombre(a.HommesRendus)).Ligne("Vivres rendus", MotsDuPays.Masse(a.VivresRendusKg)); var renvoyer = new Geste(RENVOYER, "AlertesEtOrdres/renvoyer", () => { Renoncer(); m.Confirmer("renvoi " + id, "Renvoyer cette armée", "AlertesEtOrdres/renvoyer", null, IntentionsDeGuerre.Renvoyer(e.Maison, id), "Renvoi de l'armée", null, rendus); }, rendus).Si(MotsDuPays.Raison(a.RefusDuRenvoi, e.Maison)).Tenu(ordre == OrdreDuJour.RENVOYER);
            f.Rangee("Ordres", 46, null, null, false, Case.Icone("BarreDuPays/hommes", 28), Case.Valeur(TexteDuMonde.Nombre(a.Hommes), Ton.Titre, -1, Pieces.TITRE), Case.Icone("ModesDeCarte/vivres", 28), Case.Valeur(MotsDuPays.Duree(jours), ton == Ton.Normal ? Ton.Titre : ton, -1, Pieces.TITRE), Case.Jauge(jours is double j ? (float)(j / TROIS_MOIS) : 0, 80, ton), Case.Libelle(""), Case.Bouton(marcher, LARGE, COTE), Case.Bouton(assieger, LARGE, COTE), Case.Bouton(chef, LARGE, COTE), Case.Bouton(renvoyer, LARGE, COTE), Case.Bouton(new Geste(CENTRER, "Cabinet/centrer", () => m.Voir(ici), "Ramène la vue sur cette armée."), LARGE, COTE));
            Route(f, a, jours); Siege(f, a); Cadre.sizeDelta = new Vector2(LARGEUR, Pieces.ENTETE + 2 + f.Finir(6));
        }

        // Où va l'armée : la terre qu'on désigne, sinon la bataille qui l'attend, l'ordre du jour, ou ce qu'elle fait déjà. Au camp et sans ordre, rien ne s'écrit. Une route se dit en jours : les km que
        // le monde en sert sont freinés par le relief, trois ou quatre fois ce que la carte montre en montagne.
        void Route(Feuille f, OrdresDUneArmee a, double? jours)
        {
            void Dire(string signe, string libelle, string valeur, Ton ton = Ton.Titre, Bulle b = null, params Case[] gestes) => f.Rangee(ROUTE, 30, b, null, false, new[] { Case.Icone(signe), Case.Libelle(libelle), Case.Valeur(valeur, ton) }.Concat(gestes).ToArray());
            Bulle DeLaMarche(string nom, long duree) => new Bulle("Vers " + nom).Ligne("Marche", TexteDuMonde.Jours(duree)).Ligne("Vivres pour", MotsDuPays.Duree(jours), jours < duree ? Ton.Mauvais : Ton.Normal);
            if (EnVisee) { f.Rangee(ROUTE, 30, null, null, false, Case.Icone("Cabinet/centrer"), Case.Libelle("Choisissez une terre sur la carte", Ton.Section)); return; }
            if (Visee is long but && !donnee)
            {
                string nom = e.NomDuLieu(but); var renoncer = Case.Bouton(new Geste(RENONCER, "Cabinet/croix", Renoncer, new Bulle(RENONCER, null, "Échap")), 34, 16);
                if (Marche == null) Dire("AlertesEtOrdres/marche", "Vers " + nom, devis.Absence ?? MotsDuPays.EN_LECTURE, devis.Absence == null ? Ton.Sourd : Ton.Mauvais, null, renoncer);
                else if (Marche.Refus != null) Dire("AlertesEtOrdres/marche", "Vers " + nom, MotsDuPays.Raison(Marche.Refus, e.Maison), Ton.Mauvais, null, renoncer);
                else if (aDonner || !Courts(a, Marche)) Dire("AlertesEtOrdres/marche", "Vers " + nom, TexteDuMonde.Jours(Marche.Jours), Ton.Titre, DeLaMarche(nom, Marche.Jours));
                else Dire("AlertesEtOrdres/marche", "Vers " + nom, TexteDuMonde.Jours(Marche.Jours) + ", vivres pour " + MotsDuPays.Duree(jours), Ton.Mauvais, DeLaMarche(nom, Marche.Jours), Case.Bouton(new Geste(CONFIRMER, "AlertesEtOrdres/coche", () => Confirmer(), new Bulle(CONFIRMER, null, "Entrée")).Grave(), 34, 16), renoncer);
            }
            else if (EnBataille(a) is EngagementLu bataille) { long id = bataille.Identifiant; var dite = MotsDeLaGuerre.DeLaBataille(e, bataille); Dire(MotsDeLaGuerre.ENGAGER, MotsDeLaGuerre.Titre(e, bataille), "à livrer", Ton.Mauvais, dite, Case.Bouton(new Geste(VOIR_LA_BATAILLE, MotsDeLaGuerre.ENGAGER, () => m.Bataille(id), dite).Grave(), 34, 16)); }
            else if (Vers is long demain) { string nom = e.NomDuLieu(demain); Dire("AlertesEtOrdres/marche", "Vers " + nom, Marche == null || Marche.Refus != null ? DEMAIN : TexteDuMonde.Jours(Marche.Jours) + " · " + DEMAIN, Ton.Titre, Marche == null || Marche.Refus != null ? null : DeLaMarche(nom, Marche.Jours)); }
            else if (a.Ordre != null) { string ici = DossierTerritoire.De(e.NomDuLieu(a.CellId)); if (a.Ordre.Type == OrdreDuJour.ASSIEGER) Dire("AlertesEtOrdres/siege", "Siège " + ici, "commence demain"); else if (a.Ordre.Type == OrdreDuJour.DONNER_L_ASSAUT) Dire(MotsDeLaGuerre.ECHELLE, "Assaut " + ici, "demain"); else Dire("AlertesEtOrdres/renvoyer", "Renvoi", "demain"); }
            else if (a.Destination != null) { string nom = e.NomDuLieu(a.Destination.CellId); Dire("AlertesEtOrdres/marche", "Vers " + nom, a.Arrivee == null ? MotsDuPays.ABSENTE : "encore " + TexteDuMonde.Jours(a.Arrivee.Jours), jours < a.Arrivee?.Jours ? Ton.Mauvais : Ton.Titre, a.Arrivee == null ? null : DeLaMarche(nom, a.Arrivee.Jours)); }
            else if (a.Siege is long place) { var siege = e.SiegeDevant(place); Dire("AlertesEtOrdres/siege", "Siège " + DossierTerritoire.De(e.NomDuLieu(place)), siege == null ? "" : "depuis " + PagesDuPays.Depuis(e, siege), Ton.Titre, siege == null ? null : PagesDuPays.DuSiege(e, siege)); }
        }

        // La place devant laquelle elle campe : ce qui la défend et ce qu'on a bâti contre elle, le prochain ouvrage, puis l'assaut, tel que le capitaine le juge. Une armée qu'une
        // bataille attend n'a pas d'assaut à donner : elle la livre d'abord.
        void Siege(Feuille f, OrdresDUneArmee a)
        {
            if (!(a.Siege is long place) || !(e.SiegeDevant(place) is SiegeLu s)) return; f.Piece(duSiege.Cadre, PiecesDeProvince.RangeeDeChiffres.HAUTEUR); duSiege.Ecrire(MotsDeLaGuerre.DuSiege(s, false));
            if (MotsDeLaGuerre.Prochain(s.Travaux) is (string signe, string nom)) f.Rangee(OUVRAGE, 28, MotsDeLaGuerre.DuProchain(s.Travaux), null, false, Case.Icone(signe), Case.Libelle(nom), Case.Valeur(MotsDeLaGuerre.Dans(s.Travaux.JoursRestants), Ton.Titre));
            if (a.Assaut == null || EnBataille(a) != null) return; long id = a.Identifiant; string ici = DossierTerritoire.De(e.NomDuLieu(place)); var donner = new Geste(DONNER_L_ASSAUT, MotsDeLaGuerre.ECHELLE, () => { Renoncer(); m.Ordonner(IntentionsDeGuerre.DonnerLAssaut(e.Maison, id), "Assaut " + ici); }, new Bulle("Assaut " + ici, "Demain, vos hommes montent aux murs.")).Avec(DONNER_L_ASSAUT).Si(MotsDuPays.Raison(a.Assaut.Refus, e.Maison)).Tenu(a.Ordre?.Type == OrdreDuJour.DONNER_L_ASSAUT).Grave();
            var avis = a.Assaut.Avis; f.Rangee(AVIS, 42, avis == null ? null : MotsDeLaGuerre.Dire(avis), null, false, Case.Icone(MotsDeLaGuerre.CAPITAINE, 26), Case.Valeur(avis == null ? "" : "Un assaut serait"), Case.Valeur(avis?.Mot, avis == null ? Ton.Normal : MotsDeLaGuerre.DeLAvis(avis.Cle)), Case.Libelle(""), Case.Bouton(donner, 176, 22));
        }
    }
}
