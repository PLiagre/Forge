using System;
using System.Linq;
using System.Threading.Tasks;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // En bas au milieu, ou à côté du volet sur un écran étroit, l'armée que le joueur tient : ses hommes, ses vivres, et ses ordres. Marcher demande une terre : un clic sur la carte la vise, le monde
    // rend la route et ses jours, et rien ne part avant qu'on confirme. L'armée partie ou perdue, la fiche se ferme.
    public sealed class FicheDArmee
    {
        public const string NOM = "Armée choisie", MARCHER = "Marcher", ASSIEGER = "Assiéger", RENVOYER = "Renvoyer", CENTRER = "Centrer la carte", CONFIRMER = "Confirmer la marche", RENONCER = "Renoncer à la marche";
        public const float LARGEUR = 560, BAS = 10; const float MARGE = 10, PAGE = LARGEUR - 2 * MARGE, TROIS_MOIS = 90, ECART = 8;

        public readonly RectTransform Cadre; readonly Feuille feuille; readonly Text titre; readonly RawImage icone; readonly EtatDuPays e; readonly MainDuJoueur m; readonly Func<string, long, Lecture<OrdresDeGuerre>> lire;
        readonly RectTransform toile; float large = -1; Task<(long armee, long cellule, Lecture<OrdresDeGuerre> lue)> vol; int version = -1; bool aRecrire; string iconeMontree, absence;

        // L'armée tenue, la terre visée et la marche que le monde en dit ; et si le prochain clic sur la carte vise une terre.
        public long? Choisie { get; private set; } public long? Visee { get; private set; } public MarcheLue Marche { get; private set; } public bool EnVisee { get; private set; }
        public bool LectureEnVol => vol != null;

        // `lire` : le devis des ordres d'une maison, une terre visée.
        public FicheDArmee(Transform toile, EtatDuPays etat, MainDuJoueur main, Func<string, long, Lecture<OrdresDeGuerre>> lire)
        {
            e = etat; m = main; this.lire = lire; this.toile = (RectTransform)toile; Cadre = Pieces.Panneau(toile, NOM, Pieces.BAS_MILIEU, 0, BAS, LARGEUR, 100); var tete = Pieces.Entete(Cadre, "BarreDuPays/hommes", "", () => Choisir(null), "Lâche cette armée."); titre = tete.titre; icone = tete.icone;
            feuille = new Feuille(SocleInterface.Cadre(Cadre, "Page", MARGE, Pieces.ENTETE + 2, PAGE, 0), PAGE); Cadre.gameObject.SetActive(false);
        }

        OrdresDUneArmee Tenue => Choisie == null ? null : e.Ordres?.Armees.FirstOrDefault(a => a.Identifiant == Choisie);

        public void Choisir(long? armee) { if (Choisie == armee) return; Choisie = armee; Renoncer(); Cadre.gameObject.SetActive(armee != null); }
        public void Renoncer() { Visee = null; Marche = null; EnVisee = false; absence = null; aRecrire = true; }
        // La terre où l'armée tenue irait. Rien ne part : le monde dit d'abord la route.
        public void Viser(long cellule) { if (Tenue == null) return; Visee = cellule; Marche = null; EnVisee = false; absence = null; aRecrire = true; Demander(); }
        void Demander() { if (vol != null || Visee == null || Choisie == null || e.Maison == null || lire == null) return; long armee = Choisie.Value, cellule = Visee.Value; string maison = e.Maison; vol = Task.Run(() => (armee, cellule, lire(maison, cellule))); }

        // Au milieu de l'écran, sauf s'il est trop étroit : la fiche se range alors à droite du volet, au-dessus de la rangée des modes.
        void Placer() { large = toile.rect.width; float x = Volet.X + Volet.LARGEUR + ECART + (LARGEUR - large) / 2; Cadre.anchoredPosition = x > 0 ? new Vector2(x, 2 * LegendeDeCarte.BORD + Pieces.BOUTON) : new Vector2(0, BAS); }

        // À chaque image.
        public void Afficher()
        {
            if (toile.rect.width != large) Placer();
            if (vol != null && vol.IsCompleted)
            {
                var fini = vol; vol = null; if (fini.IsFaulted) absence = "Le monde ne dit rien de cette route."; else if (fini.Result.armee != Choisie || fini.Result.cellule != Visee) Demander();
                else { Marche = fini.Result.lue.Presente ? fini.Result.lue.Donnees.Armees.FirstOrDefault(a => a.Identifiant == Choisie)?.Marche : null; absence = Marche == null ? "Le monde ne dit rien de cette route." : null; }
                aRecrire = true;
            }
            if (Choisie == null || version == e.Version && !aRecrire) return; version = e.Version; aRecrire = false; var a = Tenue; if (a == null) { if (e.Ordres != null) Choisir(null); return; }
            string signe = PagesDuPays.IconeDArmee(a); if (signe != iconeMontree) { iconeMontree = signe; icone.texture = SocleInterface.Planche(signe); } Pieces.Couper(titre, PagesDuPays.NomDArmee(e, a), LARGEUR - 96); Ecrire(a);
        }

        void Ecrire(OrdresDUneArmee a)
        {
            var f = feuille; f.Commencer(); double? jours = PagesDuPays.JoursDeVivres(e, a); var ton = e.Alertes != null && e.Alertes.Alertes.Any(x => x.Sorte == "vivres" && x.Cas.Any(c => c.Armee == a.Identifiant)) ? Ton.Mauvais : Ton.Normal; const float LARGE = 46, COTE = 28;
            var marcher = new Geste(MARCHER, "AlertesEtOrdres/marche", () => { bool viser = !EnVisee; Renoncer(); EnVisee = viser; }, new Bulle(MARCHER, "Vers une terre de la carte.", "Clic droit")).Tenu(EnVisee || Visee != null); long id = a.Identifiant, ici = a.CellId; string lieu = e.NomDuLieu(ici, a.Rang);
            var assieger = new Geste(ASSIEGER, "AlertesEtOrdres/siege", () => m.Ordonner(IntentionsDeGuerre.Assieger(e.Maison, id), "Siège " + DossierTerritoire.De(lieu)), new Bulle("Assiéger " + lieu)).Si(MotsDuPays.Raison(a.RefusDuSiege, e.Maison)).Tenu(a.Siege != null);
            var rendus = new Bulle(RENVOYER).Ligne("Hommes rendus", TexteDuMonde.Nombre(a.HommesRendus)).Ligne("Vivres rendus", MotsDuPays.Masse(a.VivresRendusKg)); var renvoyer = new Geste(RENVOYER, "AlertesEtOrdres/renvoyer", () => m.Confirmer("renvoi " + id, "Renvoyer cette armée", "AlertesEtOrdres/renvoyer", null, IntentionsDeGuerre.Renvoyer(e.Maison, id), "Renvoi de l'armée", null, rendus), rendus).Si(MotsDuPays.Raison(a.RefusDuRenvoi, e.Maison));
            f.Rangee("Ordres", 46, null, null, false, Case.Icone("BarreDuPays/hommes", 28), Case.Valeur(TexteDuMonde.Nombre(a.Hommes), Ton.Titre, -1, Pieces.TITRE), Case.Icone("ModesDeCarte/vivres", 28), Case.Valeur(MotsDuPays.Duree(jours), ton == Ton.Normal ? Ton.Titre : ton, -1, Pieces.TITRE), Case.Jauge(jours is double j ? (float)(j / TROIS_MOIS) : 0, 80, ton), Case.Libelle(""), Case.Bouton(marcher, LARGE, COTE), Case.Bouton(assieger, LARGE, COTE), Case.Bouton(renvoyer, LARGE, COTE), Case.Bouton(new Geste(CENTRER, "Cabinet/centrer", () => m.Voir(ici), "Ramène la vue sur cette armée."), LARGE, COTE));
            if (EnVisee) f.Rangee("Destination", 30, null, null, false, Case.Icone("Cabinet/centrer"), Case.Libelle("Choisissez une terre sur la carte", Ton.Section));
            else if (Visee is long but)
            {
                string nom = e.NomDuLieu(but), refus = Marche == null ? absence ?? MotsDuPays.EN_LECTURE : MotsDuPays.Raison(Marche.Refus, e.Maison);
                f.Rangee("Destination", 30, Marche == null || Marche.Refus != null ? null : new Bulle("Vers " + nom).Ligne("Route", TexteDuMonde.Nombre((long)Math.Round(Marche.Km)) + " km").Ligne("Marche", TexteDuMonde.Jours(Marche.Jours)).Ligne("Vivres pour", MotsDuPays.Duree(jours), jours < Marche.Jours ? Ton.Mauvais : Ton.Normal), null, false, Case.Icone("AlertesEtOrdres/marche"), Case.Libelle("Vers " + nom), Marche == null || Marche.Refus != null ? Case.Valeur(refus, Marche == null && absence == null ? Ton.Sourd : Ton.Mauvais) : Case.Valeur(TexteDuMonde.Nombre((long)Math.Round(Marche.Km)) + " km · " + TexteDuMonde.Jours(Marche.Jours), jours < Marche.Jours ? Ton.Mauvais : Ton.Titre),
                    Case.Bouton(new Geste(CONFIRMER, "AlertesEtOrdres/coche", () => m.Ordonner(IntentionsDeGuerre.Marcher(e.Maison, id, but), "Marche vers " + nom, Renoncer), new Bulle(CONFIRMER, null, "Entrée")).Si(refus).Grave(), 34, 16), Case.Bouton(new Geste(RENONCER, "Cabinet/croix", Renoncer, new Bulle(RENONCER, null, "Échap")), 34, 16));
            }
            Cadre.sizeDelta = new Vector2(LARGEUR, Pieces.ENTETE + 2 + f.Finir(6));
        }

        // La marche visée part, si le monde la permet ; rend vrai si elle est partie.
        public bool Confirmer() { if (Visee == null || Marche == null || Marche.Refus != null || Choisie == null) return false; m.Ordonner(IntentionsDeGuerre.Marcher(e.Maison, Choisie.Value, Visee.Value), "Marche vers " + e.NomDuLieu(Visee.Value), Renoncer); return true; }
    }
}
