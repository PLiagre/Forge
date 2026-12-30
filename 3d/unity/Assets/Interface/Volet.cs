using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // Une vue d'une page : son nom, son icône, et ce qu'elle écrit.
    public sealed class Onglet
    {
        public readonly string Nom, Icone; public readonly Action<Feuille> Ecrire;
        public Onglet(string nom, string icone, Action<Feuille> ecrire) { Nom = nom; Icone = icone; Ecrire = ecrire; }
    }

    // Une page du volet : son titre, son icône ou les armes d'un pays, sa touche au rail, et ses onglets. Un onglet seul ne se montre pas : la page est lui.
    public sealed class Page
    {
        public readonly string Nom, Touche; public readonly IReadOnlyList<Onglet> Onglets; public Func<string> Titre, Icone; public Func<Texture> Armes = () => null;
        public Page(string nom, string icone, string touche, params Onglet[] onglets) { Nom = nom; Touche = touche; Onglets = onglets; Titre = () => nom; Icone = () => icone; }
    }

    // Le rail de gauche et son volet. Le rail tient une icône par page, en un ou plusieurs groupes l'un sous l'autre : le pays, puis la ville. Le volet montre une
    // page à la fois, celle du rail ou ce que le joueur vient de choisir, si bien qu'un seul panneau couvre la gauche de l'écran. Il est haut comme ce qu'il écrit, au plus comme l'écran, et défile au-delà. Il
    // se récrit quand le monde change ou qu'on le demande (`Recrire`), jamais à chaque image.
    public sealed class Volet
    {
        public const string NOM = "Volet", RAIL = "Rail";
        public const float X = 50, Y = 84, LARGEUR = 420, LARGEUR_DU_RAIL = 46, BAS = 12;
        const float MARGE = 10, PAGE = LARGEUR - 2 * MARGE, BANDE_DES_ONGLETS = 40, PAS_DU_RAIL = 46, ENTRE_DEUX_GROUPES = 8, COTE_DU_SIGNE = Pieces.ENTETE - 12;

        public readonly RectTransform Rail, Cadre; readonly RectTransform toile, defilement, contenu, bande; readonly ScrollRect glisse; readonly Feuille feuille; readonly Text titre; readonly RawImage icone; readonly IReadOnlyList<Page> pages;
        readonly List<BoutonIcone> boutons = new List<BoutonIcone>(), onglets = new List<BoutonIcone>(); readonly Dictionary<string, int> choisis = new Dictionary<string, int>(); string iconeMontree; bool aRecrire; float hauteurDeLaToile, echelle;

        public Page Montree { get; private set; }
        public Onglet OngletMontre => Montree == null ? null : Montree.Onglets[Rang(Montree)];
        // Appelé quand le volet se ferme ou change de page : la province choisie se relâche si ce n'est plus la sienne.
        public Action<Page> Change = _ => { };

        public Volet(RectTransform toile, params IReadOnlyList<Page>[] groupes)
        {
            this.toile = toile; pages = groupes.SelectMany(g => g).ToArray(); if (pages.Select(p => p.Nom).Distinct().Count() < pages.Count) throw new ArgumentException("deux pages du même nom");
            float haut = 0; Rail = SocleInterface.Cadre(toile, RAIL, 0, Y, LARGEUR_DU_RAIL, 0);
            foreach (var groupe in groupes)
            {
                float h = groupe.Count * PAS_DU_RAIL + 6; var panneau = Pieces.Panneau(Rail, "Groupe", Pieces.HAUT_GAUCHE, 0, haut, LARGEUR_DU_RAIL, h); for (int i = 0; i < groupe.Count; i++) boutons.Add(new BoutonIcone(panneau, 38, 42, 28).Placer(4, 5 + i * PAS_DU_RAIL)); haut += h + ENTRE_DEUX_GROUPES;
            }
            Rail.sizeDelta = new Vector2(LARGEUR_DU_RAIL, haut - ENTRE_DEUX_GROUPES);
            Cadre = Pieces.Panneau(toile, NOM, Pieces.HAUT_GAUCHE, X, Y, LARGEUR, 200); var tete = Pieces.Entete(Cadre, pages[0].Icone(), "", Fermer, "Ferme le volet."); titre = tete.titre; icone = tete.icone; tete.fermer.Geste.Bulle = new Bulle("Fermer", null, "Échap"); tete.fermer.Regler(tete.fermer.Geste);
            bande = SocleInterface.Cadre(Cadre, "Onglets", MARGE, Pieces.ENTETE + 6, PAGE, 32);
            defilement = SocleInterface.Cadre(Cadre, "Défilement", 0, 0, LARGEUR, 100); var surface = defilement.gameObject.AddComponent<Image>(); surface.color = Color.clear; defilement.gameObject.AddComponent<RectMask2D>(); contenu = SocleInterface.Cadre(defilement, "Page", MARGE, 0, PAGE, 0);
            glisse = defilement.gameObject.AddComponent<ScrollRect>(); glisse.content = contenu; glisse.viewport = defilement; glisse.horizontal = false; glisse.movementType = ScrollRect.MovementType.Clamped; glisse.inertia = false; glisse.scrollSensitivity = 36; Barre(); feuille = new Feuille(contenu, PAGE);
            Cadre.gameObject.SetActive(false); Allumer();
        }

        // Une barre fine au bord droit ; elle ne se montre que si la page dépasse.
        void Barre()
        {
            var piste = SocleInterface.Cadre(defilement, "Barre", 0, 0, 6, 0); piste.anchorMin = new Vector2(1, 0); piste.anchorMax = Vector2.one; piste.pivot = new Vector2(1, .5f); piste.offsetMin = new Vector2(-8, 4); piste.offsetMax = new Vector2(-2, -4); Pieces.Habiller(piste, Plaque.Rail, true);
            var aire = Pieces.Couvrir(piste, "Aire"); var poignee = SocleInterface.Cadre(aire, "Poignée", 0, 0, 0, 0); poignee.anchorMin = Vector2.zero; poignee.anchorMax = Vector2.one; poignee.offsetMin = poignee.offsetMax = Vector2.zero; var image = Pieces.Habiller(poignee, Plaque.Survol, true);
            var barre = piste.gameObject.AddComponent<Scrollbar>(); barre.direction = Scrollbar.Direction.BottomToTop; barre.handleRect = poignee; barre.targetGraphic = image; barre.navigation = new Navigation { mode = Navigation.Mode.None }; barre.SetValueWithoutNotify(1); glisse.verticalScrollbar = barre; glisse.verticalScrollbarVisibility = ScrollRect.ScrollbarVisibility.Permanent;
        }

        int Rang(Page page) => choisis.TryGetValue(page.Nom, out int i) && i < page.Onglets.Count ? i : 0;

        // Le rail et sa touche : la page ouverte se referme.
        public void Basculer(string nom) { if (Montree != null && Montree.Nom == nom) Fermer(); else Ouvrir(nom); }
        public void Ouvrir(string nom, string onglet = null)
        {
            var page = pages.First(p => p.Nom == nom); if (onglet != null) for (int i = 0; i < page.Onglets.Count; i++) if (page.Onglets[i].Nom == onglet) choisis[nom] = i; Montrer(page);
        }
        // Montre une page que le rail ne porte pas : la province choisie, une maison de la ville. `duHaut` : ce qu'elle regarde a changé, elle se relit depuis son début.
        public void Montrer(Page page, bool duHaut = false) { if (page == null) throw new ArgumentNullException(nameof(page)); var avant = Montree; Montree = page; if (avant != page || duHaut) contenu.anchoredPosition = new Vector2(MARGE, 0); if (avant != page) Change(avant); Cadre.gameObject.SetActive(true); Allumer(); Ecrire(); }
        public void Fermer() { if (Montree == null) return; var avant = Montree; Montree = null; Cadre.gameObject.SetActive(false); Allumer(); Change(avant); }
        public void Choisir(int onglet) { if (Montree == null || onglet < 0 || onglet >= Montree.Onglets.Count) return; choisis[Montree.Nom] = onglet; contenu.anchoredPosition = new Vector2(MARGE, 0); Ecrire(); }

        void Allumer() { for (int i = 0; i < pages.Count; i++) { var p = pages[i]; boutons[i].Regler(new Geste(p.Nom, p.Icone(), () => Basculer(p.Nom), new Bulle(p.Nom, null, p.Touche)).Tenu(Montree == p)); } }

        public void Recrire() => aRecrire = true;
        // À chaque image.
        public void Afficher() { if (toile.rect.height != hauteurDeLaToile || titre.pixelsPerUnit != echelle) aRecrire = true; if (aRecrire) Ecrire(); }

        void Ecrire()
        {
            aRecrire = false; hauteurDeLaToile = toile.rect.height; echelle = titre.pixelsPerUnit; if (Montree == null) return; var page = Montree; string signe = page.Icone(); var armes = page.Armes(); if (armes != null) { iconeMontree = null; icone.texture = armes; } else if (signe != iconeMontree) { iconeMontree = signe; icone.texture = SocleInterface.Planche(signe); }
            icone.rectTransform.sizeDelta = new Vector2(armes == null ? COTE_DU_SIGNE : COTE_DU_SIGNE / Blasons.PROPORTION, COTE_DU_SIGNE); Pieces.Couper(titre, page.Titre(), LARGEUR - 90);
            int n = page.Onglets.Count, rang = Rang(page); bool plusieurs = n > 1; if (bande.gameObject.activeSelf != plusieurs) bande.gameObject.SetActive(plusieurs); while (plusieurs && onglets.Count < n) onglets.Add(new BoutonIcone(bande, 40, 32, 22).Placer(onglets.Count * 42, 0));
            for (int i = 0; i < onglets.Count; i++) { int ici = i; onglets[i].Montrer(i < n); if (i < n) onglets[i].Regler(new Geste(page.Onglets[i].Nom, page.Onglets[i].Icone, () => Choisir(ici), new Bulle(page.Onglets[i].Nom)).Tenu(i == rang)); }
            float haut = Pieces.ENTETE + 4 + (plusieurs ? BANDE_DES_ONGLETS : 0); feuille.Commencer(); page.Onglets[rang].Ecrire(feuille); float h = feuille.Finir(8), place = Mathf.Max(160, hauteurDeLaToile - Y - BAS - haut - 2), vue = Mathf.Min(h, place);
            defilement.anchoredPosition = new Vector2(0, -haut); defilement.sizeDelta = new Vector2(LARGEUR, vue); Cadre.sizeDelta = new Vector2(LARGEUR, haut + vue + 2); glisse.vertical = h > vue + .5f; glisse.verticalScrollbar.gameObject.SetActive(glisse.vertical); if (!glisse.vertical) contenu.anchoredPosition = new Vector2(MARGE, 0);
        }
    }
}
