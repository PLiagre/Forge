using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Le plan du bourg d'une terre, vu d'en haut, le nord au-dessus : ses rues, ses maisons, ses parcelles et ses chantiers, tels que `/plan` les sert. Sur une
    // terre du joueur, on y trace une rue : chaque clic pose un point, sa largeur et ses foyers se règlent à côté, et rien ne part avant qu'on confirme.
    public sealed class DossierBourg
    {
        public const string NOM = "Plan du bourg", TRACER = "Tracer une rue", CONFIRMER = "Confirmer la rue", EFFACER = "Effacer le dernier point", RENONCER = "Renoncer au tracé", SURFACE = "Tracé du bourg";
        public const double PERIODE_S = 2; public const float X = 480, Y = 160, LARGEUR = 1160, HAUTEUR = 640;
        const float MARGE = 10, COLONNE = 292, LARGEUR_ORDINAIRE = 6, LARGEUR_MAXIMALE = 12, FOYERS_MAXIMUM = 20;
        // Ce que le plan laisse sous lui et à sa droite, quand la toile est plus petite que lui.
        const float PIED = 24, PAS_DU_PIED = 104, SOUS = 48, A_DROITE = 8;
        // Ce que le dessin montre, et la teinte du socle où il le dessine : le pied du plan la redit, à l'encre sur le papier.
        static readonly (string nature, string nom, string icone, string teinte)[] NATURES = { ("rue", "Rues", "Cabinet/chemins", "accent"), ("maison", "Maisons", "Cabinet/maisons", "encre"), ("parcelle", "Parcelles", "Cabinet/plan", "or"), ("chantier", "Chantiers", "AlertesEtOrdres/chantier", "alerte") };

        public readonly RectTransform Cadre; readonly RectTransform toile, papier; readonly Feuille feuille; readonly DessinBourg dessin; readonly Text titre; readonly EtatDuPays e; readonly MainDuJoueur m; readonly LectureDossier lecture; readonly List<Vector2> points = new List<Vector2>();
        PlanBourg plan; DocumentDuMonde dessine; string absence; double prochaine; int version = -1; bool aRecrire; float largeur = LARGEUR_ORDINAIRE, foyers = 1;

        public long? Cellule { get; private set; } public bool Ouvert => Cellule != null; public PlanBourg Plan => plan; public string Absence => absence;
        // Le tracé en cours, et ses points, en mètres du plan.
        public bool EnTrace { get; private set; } public IReadOnlyList<Vector2> Points => points;

        public DossierBourg(Transform toile, EtatDuPays etat, MainDuJoueur main, LectureDossier lecture)
        {
            e = etat; m = main; this.lecture = lecture; this.toile = (RectTransform)toile; Cadre = Pieces.Panneau(toile, NOM, Pieces.HAUT_GAUCHE, X, Y, LARGEUR, HAUTEUR); titre = Pieces.Entete(Cadre, "Cabinet/plan", NOM, Fermer, "Ferme le plan.").titre;
            papier = SocleInterface.Cadre(Cadre, "Papier", MARGE, Pieces.ENTETE + MARGE, 0, 0); var fond = papier.gameObject.AddComponent<Image>(); fond.color = SocleInterface.Couleur("papier"); fond.raycastTarget = true;
            for (int i = 0; i < NATURES.Length; i++)
            {
                var trait = Pieces.Ancrer(SocleInterface.Cadre(papier, "Trait", 0, 0, 16, 5), Pieces.BAS_GAUCHE, 12 + i * PAS_DU_PIED, PIED - 14).gameObject.AddComponent<Image>(); trait.color = SocleInterface.Couleur(NATURES[i].teinte); trait.raycastTarget = false;
                var ecrit = Pieces.Ecrire(papier, "Nature", NATURES[i].nom, 0, 0, PAS_DU_PIED - 34, PIED, Pieces.PETIT); ecrit.color = SocleInterface.Couleur("encre"); Pieces.Ancrer(ecrit.rectTransform, Pieces.BAS_GAUCHE, 34 + i * PAS_DU_PIED, 0);
            }
            var surface = Pieces.Couvrir(papier, SURFACE, 0, 0, 0, PIED); dessin = surface.gameObject.AddComponent<DessinBourg>(); dessin.raycastTarget = false; dessin.Pointer = Poser;
            feuille = new Feuille(Pieces.Ancrer(SocleInterface.Cadre(Cadre, "Page", 0, 0, COLONNE, 0), Pieces.HAUT_DROITE, MARGE, Pieces.ENTETE + 2), COLONNE); Cadre.gameObject.SetActive(false);
        }

        // Aussi grand que son dessin le demande, au plus ce que la toile lui laisse.
        void Placer()
        {
            float large = toile.rect.width > 0 ? Mathf.Min(LARGEUR, toile.rect.width - X - A_DROITE) : LARGEUR, haut = toile.rect.height > 0 ? Mathf.Min(HAUTEUR, toile.rect.height - Y - SOUS) : HAUTEUR; var taille = new Vector2(large, haut); if (Cadre.sizeDelta == taille && papier.sizeDelta.x > 0) return;
            Cadre.sizeDelta = taille; papier.sizeDelta = new Vector2(large - COLONNE - 3 * MARGE, haut - Pieces.ENTETE - 2 * MARGE); dessin.SetVerticesDirty(); aRecrire = true;
        }

        public void Ouvrir(long cellule)
        {
            if (Cellule != cellule) { Cellule = cellule; lecture.Vider(); plan = null; dessine = null; absence = null; dessin.Afficher(null); prochaine = 0; Renoncer(); } aRecrire = true; Cadre.SetAsLastSibling(); Cadre.gameObject.SetActive(true);
        }
        public void Fermer() { if (Cellule == null) return; Renoncer(); Cellule = null; lecture.Vider(); Cadre.gameObject.SetActive(false); }
        // Un tracé abandonné ne laisse rien.
        public void Renoncer() { EnTrace = false; points.Clear(); dessin.raycastTarget = false; dessin.Esquisser(Array.Empty<Vector2>()); aRecrire = true; }

        // Le joueur trace chez lui seulement : c'est le registre du monde qui dit à qui est ce bourg.
        bool Permis => Cellule is long c && e.Registre?.Terre(c)?.Tenue == "vous";
        // Un clic sur le plan, pendant un tracé, y pose un point.
        public void Poser(Vector2 point) { if (!EnTrace || !Permis) return; points.Add(point); Esquisser(); }
        void Esquisser() { dessin.Esquisser(points.ToArray()); aRecrire = true; }

        // À chaque image.
        public void Afficher(double maintenant)
        {
            if (!(Cellule is long cellule)) return; Placer(); if (!lecture.EnCours && maintenant >= prochaine) { prochaine = maintenant + PERIODE_S; _ = lecture.Actualiser("/plan?cell=" + cellule.ToString(CultureInfo.InvariantCulture)); } Reprendre(cellule);
            if (EnTrace && !Permis) Renoncer(); if (version == e.Version && !aRecrire) return; version = e.Version; aRecrire = false; Pieces.Couper(titre, NOM + " · " + e.NomDuLieu(cellule), Cadre.sizeDelta.x - 96); Ecrire(cellule);
        }

        // Le dernier plan servi, redessiné quand il change. Un plan que le monde refuse s'efface, et le dit.
        void Reprendre(long cellule)
        {
            string manque = lecture.Erreur; var lu = lecture.Document; if (lu != null && manque == null && lu != dessine) { dessine = lu; aRecrire = true; try { plan = new PlanBourg(lu, cellule); absence = null; dessin.Afficher(plan); } catch (ArgumentException x) { manque = x.Message; } }
            if (manque == null || manque == absence) return; absence = manque; plan = null; dessin.Afficher(null); aRecrire = true;
        }

        void Ecrire(long cellule)
        {
            var f = feuille; f.Commencer(); f.Section("Plan"); if (plan == null) f.Note(absence == null ? MotsDuPays.EN_LECTURE : "Le monde ne dit rien de ce bourg.", absence == null ? Ton.Sourd : Ton.Mauvais);
            else
            {
                foreach (var (nature, nom, icone, _) in NATURES) f.Ligne(icone, nom, TexteDuMonde.Nombre(plan.Traces.Count(t => t.Nature == nature)), Ton.Titre);
                f.Ligne("Cabinet/cadre", "Largeur du cadre", dessin.PixelsParMetre > 0 ? TexteDuMonde.Nombre((long)Math.Round(papier.sizeDelta.x / dessin.PixelsParMetre)) + " m" : MotsDuPays.ABSENTE, Ton.Sourd);
            }
            if (plan != null && Permis) Rue(f, cellule); f.Finir();
        }

        void Rue(Feuille f, long cellule)
        {
            f.Section("Rue"); if (!EnTrace) { f.Gestes(new Geste(TRACER, "Cabinet/chemins", () => { EnTrace = true; dessin.raycastTarget = true; aRecrire = true; }, "Chaque clic sur le plan pose un point.").Avec(TRACER)); return; }
            f.Ligne("Cabinet/centrer", "Points posés", TexteDuMonde.Nombre(points.Count), points.Count < 2 ? Ton.Attention : Ton.Titre); f.Ligne("Cabinet/cadre", "Longueur", TexteDuMonde.Nombre((long)Math.Round(Longueur())) + " m");
            f.Quantite("Largeur", "Cabinet/chemins", largeur, LARGEUR_MAXIMALE, v => TexteDuMonde.Nombre((long)Mathf.Max(1, Mathf.Round(v))) + " m", v => { largeur = Mathf.Max(1, Mathf.Round(v)); aRecrire = true; }, new Bulle("Largeur de la rue"));
            f.Quantite("Foyers", "ModesDeCarte/population", foyers, FOYERS_MAXIMUM, v => { long n = (long)Mathf.Max(1, Mathf.Round(v)); return TexteDuMonde.Nombre(n) + (n > 1 ? " foyers" : " foyer"); }, v => { foyers = Mathf.Max(1, Mathf.Round(v)); aRecrire = true; }, new Bulle("Foyers au chantier"));
            string metres = ((long)largeur).ToString(CultureInfo.InvariantCulture), bras = ((long)foyers).ToString(CultureInfo.InvariantCulture), nom = e.NomDuLieu(cellule);
            f.Gestes(new Geste(CONFIRMER, "AlertesEtOrdres/coche", () => m.Ordonner(OrdreRue.Creer(e.Maison, cellule, points.ToArray(), metres, bras), "Rue à " + nom, Renoncer), CONFIRMER + ".").Avec("Confirmer").Si(points.Count < 2 ? "Posez au moins deux points sur le plan." : null).Grave(),
                new Geste(EFFACER, "Cabinet/moins", () => { points.RemoveAt(points.Count - 1); Esquisser(); }, EFFACER + ".").Si(points.Count == 0 ? "Aucun point posé." : null), new Geste(RENONCER, "Cabinet/croix", Renoncer, new Bulle(RENONCER, null, "Échap")));
        }
        float Longueur() { float l = 0; for (int i = 1; i < points.Count; i++) l += Vector2.Distance(points[i - 1], points[i]); return l; }
    }
}
