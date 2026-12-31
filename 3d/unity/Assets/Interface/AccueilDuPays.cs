using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // L'accueil, tant que le monde n'a ni accepté le choix du joueur ni servi sa maison : les départs conseillés, la fiche du pays montré, et « Commencer ». Un pays
    // se prend dans la liste ou sur la carte ; le premier dont la ville est bâtie l'est d'avance, pour qu'un clic suffise. Le reçu accepté ferme l'accueil, puis
    // un seul jour se joue : le monde n'applique un choix qu'au jour suivant, et le pays s'ouvre aussitôt. Le temps, lui, reste en pause.
    // Tout ce qui s'écrit vient de `/jouables`, de `/terres` (le pays d'une terre, sa maison, ses habitants) et de `/pays` (les habitants de la maison avec ses
    // vassaux) : l'accueil n'additionne rien, et chaque nombre dit ce qu'il compte. Une classe simple : le cabinet l'appelle à chaque image.
    public sealed class AccueilDuPays
    {
        public const string TITRE = "Choisissez votre pays", CONSEILLES = "Départs conseillés", COMMENCER = "Commencer", AUCUN = "Aucun pays choisi";
        public const string SANS_PAYS = "Choisissez d'abord un pays.", NON_JOUABLE = "Ce pays ne se joue pas.", ENVOI = "Le monde reçoit votre choix.";
        public const string DU_PAYS = "Habitants du pays", AVEC_LES_VASSAUX = "Avec ses vassaux", REGNE = "Règne aussi sur", SIEGE = "Siège", SUZERAIN = "Suzerain", VILLE = "Ville";
        public const string BATIE = "à bâtir et à visiter", PAS_BATIE = "pas encore";
        public const float X = 4, Y = 50, LARGEUR = 420;
        const string SANS_NOM = "Pays sans nom", MAISON_SANS_NOM = "Maison sans nom"; const float MARGE = 10, PAGE = LARGEUR - 2 * MARGE, HAUTEUR_DE_COMMENCER = 42;

        readonly RectTransform panneau; readonly Feuille feuille; readonly BoutonIcone commencer;
        readonly Func<LecturePartie> partie; readonly Func<TerresDeLaCarte> terres; readonly Func<string, Lecture<TerresDuPays>> lireHabitants; readonly Func<Lecture<JourJoue>> jouerUnJour; readonly Func<string, Color?> couleur; readonly Action<long> voir;
        // Le pays montré : sa fiche jouable (nulle pour un pays que le monde ne propose pas), son identifiant, son nom et sa maison servis.
        FicheJouable montree; string paysMontre, nomMontre; IdentiteDeMaison maisonMontree; bool designe;
        bool maisonVue, recuVu, envoi, aRecrire = true; int version = -1; float echelle; TerresDeLaCarte terresEcrites; string etat = "", nomEcrit = AUCUN;
        (string maison, Lecture<TerresDuPays> lu) habitants; Task<(string, Lecture<TerresDuPays>)> vol; readonly List<string> lignes = new List<string>();

        public RectTransform Panneau => panneau;
        public Button Commencer => commencer.Clic;
        // Ouvert tant que le monde n'a ni accepté le choix ni servi de maison du joueur ; il ne revient pas si le monde manque ensuite.
        public bool Ouvert => !maisonVue && !recuVu;
        // Le nom du pays que `Lancer` a envoyé, tel qu'il se lisait à l'envoi ; nul tant que rien n'est parti.
        public string Choisi { get; private set; }
        public bool LectureEnVol => vol != null && !vol.IsCompleted;
        public FicheJouable Montree => montree;
        // Une terre du pays montré, par laquelle la carte le désigne tout entier : son siège, sinon la première qu'il tient. Nulle tant qu'aucun pays n'est montré, ou que les terres
        // ne sont pas lues.
        public long? Terre
        {
            get
            {
                var lues = terres(); if (paysMontre == null || lues == null) return null; if (cherche.pays == paysMontre && ReferenceEquals(cherche.terres, lues)) return cherche.terre;
                long? terre = montree?.Siege.CellId is long siege && lues.PaysDe(siege) == paysMontre ? siege : lues.Terres.FirstOrDefault(t => t.Pays == paysMontre)?.CellId; cherche = (paysMontre, lues, terre); return terre;
            }
        }
        (string pays, TerresDeLaCarte terres, long? terre) cherche;
        // Ce qui est écrit à l'écran : le nom du pays montré ; sa fiche, une ligne par chose dite ; ce qui empêche de commencer ; et ce que dit « Commencer » au survol. Un pays
        // désigné ne s'y lit qu'à l'image suivante.
        public string TexteDuNom => nomEcrit;
        public string TexteDeLaFiche => string.Join("\n", lignes);
        public string TexteDeLEtat => etat;
        public string PhraseDeCommencer => commencer.Bulle.Phrase;

        // `jouerUnJour` : le jour qui applique le choix ; `couleur` : celle que la carte donne à un pays ; `voir` : mène la carte sur une terre.
        public AccueilDuPays(Transform toile, Func<LecturePartie> partie, Func<TerresDeLaCarte> terres, Func<string, Lecture<TerresDuPays>> lireHabitants, Func<Lecture<JourJoue>> jouerUnJour = null, Func<string, Color?> couleur = null, Action<long> voir = null)
        {
            this.partie = partie; this.terres = terres; this.lireHabitants = lireHabitants; this.jouerUnJour = jouerUnJour; this.couleur = couleur ?? (_ => null); this.voir = voir ?? (_ => { });
            panneau = Pieces.Panneau(toile, TITRE, Pieces.HAUT_GAUCHE, X, Y, LARGEUR, 300); Pieces.Entete(panneau, "Cabinet/couronne", TITRE, null, null);
            feuille = new Feuille(SocleInterface.Cadre(panneau, "Page", MARGE, Pieces.ENTETE + 2, PAGE, 0), PAGE); commencer = new BoutonIcone(panneau, PAGE, HAUTEUR_DE_COMMENCER, 24); commencer.Libelle.fontSize = Pieces.TITRE;
            Regler(SANS_PAYS);
        }

        // Les départs conseillés servis, dans l'ordre servi : les maisons dont la ville est bâtie, puis les seigneuries de départ. Vide
        // tant que les jouables ne sont pas lus.
        public IReadOnlyList<FicheJouable> Conseilles()
        {
            var lus = partie()?.Jouables;
            return lus == null || !lus.Presente ? new FicheJouable[0] : lus.Donnees.Fiches.Where(f => f.Sorte == "seigneurie" || f.Ville.Batie).ToArray();
        }

        // Un clic sur une terre de la carte : son pays servi, la maison de ce pays, puis sa fiche jouable. Avant que les terres soient
        // lues, seul le siège d'un départ conseillé se reconnaît. Une terre sans pays ne change pas le pays montré.
        public void Designer(long cellId)
        {
            if (!Ouvert) return;
            var lues = terres();
            string pays = lues?.PaysDe(cellId);
            if (pays == null)
            {
                var siege = Conseilles().FirstOrDefault(f => f.Siege.CellId == cellId);
                if (siege != null) Prendre(siege);
                return;
            }
            var maison = lues.MaisonDuPays(pays);
            var lus = partie()?.Jouables;
            var trouvee = maison == null || lus == null || !lus.Presente ? null : lus.Donnees.Fiches.FirstOrDefault(f => f.Id == maison.Id);
            (montree, paysMontre, nomMontre, maisonMontree, designe, aRecrire) = (trouvee, pays, lues.NomDuPays(pays), maison, true, true);
        }

        // Un départ conseillé : son pays est celui de sa fiche.
        public void Prendre(FicheJouable jouable)
        {
            if (jouable == null) return;
            (montree, paysMontre, nomMontre, maisonMontree, designe, aRecrire) = (jouable, jouable.Pays.Id, jouable.Pays.Nom, null, true, true);
        }

        // Envoie le choix du pays montré, une seule requête à la fois, puis fait jouer le jour qui l'applique. La vitesse n'est pas touchée : le monde ouvert en
        // pause y reste.
        public async Task Lancer()
        {
            var lue = partie(); var choisie = montree;
            if (choisie == null || lue == null || !lue.PeutChoisir || envoi) return;
            envoi = aRecrire = true; Choisi = Nom();
            try
            {
                await lue.Choisir(choisie.Id); if (lue.Recu?.Acceptee != true || jouerUnJour == null) return;
                var joue = await Task.Run(jouerUnJour); if (!joue.Presente) Debug.LogWarning("AccueilDuPays : le jour du choix n'est pas joué, le pays s'ouvrira quand le temps partira : " + joue.Absence);
            }
            finally { envoi = false; aRecrire = true; }
        }

        public void Afficher()
        {
            var lue = partie(); var monde = lue?.Monde;
            if (monde != null && monde.Presente && monde.Donnees.MaisonDuJoueur != null) maisonVue = true;
            if (lue?.Recu?.Acceptee == true) recuVu = true;
            if (panneau.gameObject.activeSelf != Ouvert) panneau.gameObject.SetActive(Ouvert);
            if (!Ouvert) return;
            if (!designe) Prendre(Conseilles().FirstOrDefault(f => f.Ville.Batie));
            var lus = lue?.Jouables;
            if (montree != null && lus != null && lus.Presente) montree = lus.Donnees.Fiches.FirstOrDefault(f => f.Id == montree.Id) ?? montree; // la fiche du jour servi
            LireLesHabitants(); var lues = terres(); int v = lue == null ? -1 : lue.Version; float ici = commencer.Libelle.pixelsPerUnit; // la largeur d'un texte change avec l'échelle de l'écran
            if (!aRecrire && v == version && ici == echelle && ReferenceEquals(lues, terresEcrites)) return;
            aRecrire = false; version = v; echelle = ici; terresEcrites = lues; Ecrire(lue);
        }

        string Nom() => nomMontre ?? montree?.Pays.Nom ?? SANS_NOM;

        // Ce que le monde n'a pas rendu, ou pourquoi il a refusé ; vide quand rien n'empêche de choisir.
        static string Etat(LecturePartie lue)
        {
            var monde = lue?.Monde;
            if (monde == null) return "Lecture du monde…";
            if (!monde.Presente) return "Monde indisponible : " + TexteDuMonde.Absence(monde.Absence);
            if (lue.Jouables == null) return "Lecture des pays…";
            if (!lue.Jouables.Presente) return "Pays indisponibles : " + TexteDuMonde.Absence(lue.Jouables.Absence);
            var recu = lue.Recu; if (recu == null || recu.Acceptee) return ""; // un reçu accepté ferme l'accueil avant d'arriver ici
            return recu.Presente ? "Demande refusée : " + TexteDuMonde.Absence(recu.Erreur) : "Envoi non confirmé : " + TexteDuMonde.Absence(recu.Absence);
        }

        void Ecrire(LecturePartie lue)
        {
            var f = feuille; f.Commencer(); lignes.Clear(); etat = Etat(lue); nomEcrit = designe ? Nom() : AUCUN; var conseilles = Conseilles();
            if (conseilles.Count > 0) f.Section(CONSEILLES, "habitants"); foreach (var x in conseilles) Depart(f, x);
            if (designe) Fiche(f); if (etat.Length > 0) { f.Espace(4); f.Note(etat, lue?.Recu != null || lue?.Monde != null && !lue.Monde.Presente ? Ton.Mauvais : Ton.Sourd); }
            float bas = Pieces.ENTETE + 2 + f.Finir(8); commencer.Placer(MARGE, bas); panneau.sizeDelta = new Vector2(LARGEUR, bas + HAUTEUR_DE_COMMENCER + MARGE);
            Regler(!designe ? SANS_PAYS : montree == null ? NON_JOUABLE : envoi ? ENVOI : lue == null || !lue.PeutChoisir ? etat.Length > 0 ? etat : ENVOI : null);
        }
        void Regler(string refus) => commencer.Regler(new Geste(COMMENCER, "AlertesEtOrdres/vitesse", () => _ = Lancer(), new Bulle(COMMENCER, montree == null ? null : "Vous jouez " + Nom() + ".", "Entrée")).Avec(COMMENCER).Si(refus).Grave());

        // Les armes d'un pays, ou un écu à sa couleur tant qu'elles ne sont pas connues.
        Texture Ecu(string pays) => Blasons.De(partie()?.Armes?.Donnees, pays, couleur(pays) ?? SocleInterface.Couleur("metal"));

        void Depart(Feuille f, FicheJouable x)
        {
            string nom = x.Pays.Nom ?? SANS_NOM; var lues = terres(); var b = new Bulle(nom); if (x.Siege.Nom != null) b.Ligne(SIEGE, x.Siege.Nom); b.Ligne(VILLE, x.Ville.Batie ? BATIE : PAS_BATIE, x.Ville.Batie ? Ton.Bon : Ton.Sourd);
            var cases = new List<Case> { Case.Ecu(Ecu(x.Pays.Id), 18), Case.Libelle(nom) }; if (x.Ville.Batie) cases.Add(Case.Icone("Cabinet/ville", 18)); cases.Add(Case.Valeur(lues?.HabitantsDu(x.Pays.Id) is long n ? TexteDuMonde.Nombre(n) : MotsDuPays.ABSENTE, Ton.Sourd, 82));
            f.Rangee(nom, 28, b, () => { Prendre(x); if (x.Siege.CellId is long siege) voir(siege); }, designe && paysMontre == x.Pays.Id, cases.ToArray());
        }

        // La fiche du pays montré : son écu et sa maison, puis une ligne par chose à savoir avant de le prendre.
        void Fiche(Feuille f)
        {
            string maison = montree == null ? maisonMontree?.Nom : montree.Nom ?? maisonMontree?.Nom; f.Section("Votre pays"); f.Mesure(Nom(), "Cabinet/ecu", Nom(), maison == null ? MAISON_SANS_NOM : "Maison " + DossierTerritoire.De(maison), Ton.Sourd, null, null, Ecu(paysMontre));
            void Ligne(string icone, string libelle, string valeur, Ton ton = Ton.Normal, Bulle bulle = null, Action clic = null) { f.Ligne(icone, libelle, valeur, ton, bulle, clic); lignes.Add(libelle + " : " + valeur); }
            var lues = terres(); Ligne("ModesDeCarte/population", DU_PAYS, lues == null ? "en lecture…" : lues.HabitantsDu(paysMontre) is long n ? TexteDuMonde.Nombre(n) : MotsDuPays.ABSENTE); if (montree == null) return;
            var (avec, vassaux) = AvecSesVassaux(); if (avec != null) Ligne("Cabinet/ecu", AVEC_LES_VASSAUX, avec, Ton.Normal, vassaux > 0 ? new Bulle(AVEC_LES_VASSAUX).Ligne("Vassaux", TexteDuMonde.Nombre(vassaux)) : null);
            var autres = montree.Regne.Where(p => p.Id != paysMontre).Select(p => p.Nom ?? SANS_NOM).ToArray(); if (autres.Length > 0) { string noms = string.Join(", ", autres); Ligne("Cabinet/terres", REGNE, noms, Ton.Normal, new Bulle(REGNE, noms)); }
            if (montree.Siege.Nom != null) { var siege = montree.Siege; Ligne("Cabinet/capitale", SIEGE, siege.Nom, Ton.Normal, siege.CellId == null ? null : new Bulle(siege.Nom, "Y mener la carte."), siege.CellId is long c ? () => voir(c) : (Action)null); }
            Ligne("Cabinet/couronne", SUZERAIN, montree.Suzerain == null ? "aucun" : montree.Suzerain.Pays.Nom ?? montree.Suzerain.Nom ?? MAISON_SANS_NOM, montree.Suzerain == null ? Ton.Sourd : Ton.Normal);
            Ligne("Cabinet/ville", VILLE, montree.Ville.Batie ? BATIE : PAS_BATIE, montree.Ville.Batie ? Ton.Bon : Ton.Sourd, montree.Ville.Batie ? null : new Bulle(VILLE, PhraseDeRaison(montree.Ville.Raison)));
        }

        // Les habitants de la maison montrée, lus hors du fil principal, une fois par maison montrée.
        void LireLesHabitants()
        {
            if (vol != null && vol.IsCompleted)
            {
                var fini = vol; vol = null; aRecrire = true;
                habitants = fini.IsFaulted ? (habitants.maison, Lecture<TerresDuPays>.Absent("pays : " + fini.Exception.GetBaseException().Message)) : fini.Result;
            }
            string id = montree?.Id;
            if (id == null || vol != null || habitants.maison == id || lireHabitants == null) return;
            habitants = (id, null); aRecrire = true;
            vol = Task.Run(() => (id, lireHabitants(id)));
        }

        // Les habitants de la maison avec ceux de ses vassaux, d'après `/pays` ; nul quand le pays dit déjà tout : une maison sans vassal, ou dont
        // tous les vassaux sont de son pays.
        (string dit, long vassaux) AvecSesVassaux()
        {
            if (lireHabitants == null) return (null, 0); if (habitants.maison != montree.Id || habitants.lu == null) return ("en lecture…", 0); var lu = habitants.lu;
            if (!lu.Presente || lu.Donnees.MaisonId != montree.Id) return (MotsDuPays.ABSENTE, 0); int vassaux = lu.Donnees.VassauxTous.Count; return vassaux == 0 || terres()?.HabitantsDu(paysMontre) == lu.Donnees.Habitants ? (null, 0) : (TexteDuMonde.Nombre(lu.Donnees.Habitants), vassaux);
        }

        // La raison servie, en phrase : sa première lettre en capitale, un point final.
        public static string PhraseDeRaison(string raison) => char.ToUpperInvariant(raison[0]) + raison.Substring(1) + (raison.EndsWith(".") ? "" : ".");
    }
}
