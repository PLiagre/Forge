using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Montagne;
using Forge.Pont;
using Unity.Collections;
using Unity.Mathematics;
using UnityEngine;
using Random = Unity.Mathematics.Random;

namespace Forge.Bataille
{
    // Les deux armées sur le champ : leurs hommes, leurs enseignes, ce qu'elles tirent, ce qu'elles lèvent et ce qu'elles laissent. Elle joue le
    // film du monde à la durée qu'on lui donne, et ne décide de rien.
    public sealed class ArmeesDeBataille : MonoBehaviour
    {
        public BatailleLue Bataille { get; private set; }
        public Film Film { get; private set; }
        public MiseEnScene Scene { get; private set; }
        public HommesDeBataille Hommes => Scene?.Hommes;
        public FouleDeSoldats Foule { get; private set; }
        public Enseignes Enseignes { get; private set; }
        public Traits Traits { get; private set; }
        public EnginsDeSiege Engins { get; private set; }      // nuls en rase campagne
        public ChutesDeMur Chutes { get; private set; }        // de même
        public Livree[] Livrees { get; private set; }

        ReglagesDeBataille reglages; DecorDeBataille terrain; double cede; int cedant = -1; Poussiere poussiere; PoussiereDesPas pas; Pietinement pietinement; Texture2DArray armes; GesteCuit[] table; NativeArray<GesteCuit> gestes; NativeArray<float> lueurs; int[] sortes; Random alea = new Random(1234); uint graine;

        // Sans armes connues, un camp porte le gueules et l'argent, l'autre l'azur et l'or.
        public static readonly Color GUEULES = new Color(0.72f, 0.16f, 0.13f), AZUR = new Color(0.2f, 0.36f, 0.62f);
        public static Livree[] ParDefaut() => new[] { HabitsDeBataille.Du(null, "un", GUEULES), HabitsDeBataille.Du(null, "deux", AZUR) };

        public void Lever(ReglagesDeBataille reglages, BatailleLue bataille, DecorDeBataille terrain, Livree[] livrees = null, double temps = 0)
        {
            Congedier(); this.reglages = reglages; this.terrain = terrain; Bataille = bataille; Film = new Film(bataille); Livrees = livrees ?? ParDefaut(); graine = math.hash(new uint2((uint)bataille.CellId, (uint)bataille.Identifiant + 1)) | 1;
            table = Soldats.Table(reglages.corps); gestes = new NativeArray<GesteCuit>(table, Allocator.Persistent); lueurs = new NativeArray<float>(math.max(1, bataille.Troupes.Length), Allocator.Persistent); armes = Tisser(Livrees);
            // Le rang d'une troupe parmi celles de son arme et de son camp : toute une troupe de tireurs a la même arme.
            sortes = new int[bataille.Troupes.Length]; for (int i = 0; i < sortes.Length; i++) for (int j = 0; j < i; j++) if (bataille.Troupes[j].Camp == bataille.Troupes[i].Camp && bataille.Troupes[j].Arme == bataille.Troupes[i].Arme) sortes[i]++;
            Foule = Enfant("Hommes").AddComponent<FouleDeSoldats>(); Foule.Preparer(reglages.shaderSoldats, reglages.corps, armes); Enseignes = Enfant("Enseignes").AddComponent<Enseignes>(); Enseignes.Preparer(reglages.shaderEnseignes, armes, bataille.Troupes); Traits = Enfant("Traits").AddComponent<Traits>(); Traits.Preparer(reglages.shaderTraits);
            poussiere = Enfant("Poussière").AddComponent<Poussiere>(); poussiere.Preparer(reglages.montagne.shaderPoussiere); pas = new PoussiereDesPas(poussiere, bataille.Champ.Sol, bataille.Troupes.Length); pietinement = Enfant("Piétinement").AddComponent<Pietinement>(); pietinement.Preparer(reglages.shaderPietinement, new Vector2(bataille.Champ.Largeur, bataille.Champ.Profondeur), bataille.Troupes.Sum(t => t.HommesAuDepart));
            AllerA(temps); var hommes = Scene.Hommes.Tous; float boue = bataille.Champ.Sol == "boue" ? 1 : bataille.Champ.Sol == "neige" ? 0.4f : 0.3f; Foule.Vetir(Enumerable.Range(0, hommes.Length).Select(i => HabitsDeBataille.Un(hommes[i].corps, bataille.Troupes[hommes[i].troupe].Camp, Livrees[bataille.Troupes[hommes[i].troupe].Camp], hommes[i].hasard, boue)).ToList()); Montrer(0);
        }

        // Entre dans la bataille à cet instant du film : les hommes à leur place d'alors, les morts où ils sont tombés.
        public void AllerA(double temps)
        {
            Scene?.Dispose(); if (Chutes != null) Chutes.Oublier(); Film.AllerA(temps); bool Ville(TroupeDeBataille t) => Bataille.Champ.Place != null && !Bataille.Camps[t.Camp].Assaillant; int premier = 0; var premiers = new int[Bataille.Troupes.Length]; for (int i = 0; i < premiers.Length; i++) { premiers[i] = premier; premier += Bataille.Troupes[i].HommesAuDepart; }
            cedant = -1; if (Film.Pas(Film.Intervalle).Place is EtatDePlace etat) terrain.Reprendre(etat, Enumerable.Range(0, Film.Intervalle + 1).SelectMany(Feux)); Scene = new MiseEnScene(Film, new HommesDeBataille(Bataille, table, (i, rang) => HabitsDeBataille.Corps(Bataille.Troupes[i], rang, sortes[i], Ville(Bataille.Troupes[i]), math.hash(new uint3((uint)i + 1, (uint)rang + 1, graine))), graine), graine, terrain.Place, terrain.Relief) { AuPas = AuPas }; Traits.Oublier(); poussiere.Oublier(); pietinement.Refaire(Film, Scene.Hommes);
            if (Scene.Assaut != null) { if (Engins == null) Engins = Enfant("Engins").AddComponent<EnginsDeSiege>(); Engins.Reprendre(terrain.Ville, terrain.Hauteur, Scene); Guetter(); }
        }

        // Les pans que les machines battent, et ceux qu'elles ont entamés, se rompent d'avance : ils peuvent céder d'un pas à l'autre.
        void Guetter()
        {
            if (Chutes == null) { Chutes = Enfant("Chutes").AddComponent<ChutesDeMur>(); Chutes.Menee = true; Chutes.Preparer(reglages.montagne.shaderFracas, terrain.Ville, terrain.Hauteur, poussiere); terrain.Tombe = pan => Chutes.Tomber(pan, Film.Temps); Engins.Coup = (ou, vers) => Chutes.Frapper(ou, vers, true, 0.35f); }
            Viser(); if (terrain.Siege != null) terrain.Siege.Montrer(Film.Temps, 0);
            foreach (int rang in Bataille.Moyens.Machines.Concat(Film.Pas(Film.Intervalle).Place.Degats.Where(d => d.EstUnPan && d.Reste > 0).Select(d => d.Rang)).Distinct()) Chutes.Guetter(terrain.Pan(rang));
        }

        // Les machines tirent au rythme du monde : leur pierre frappe à l'instant où ce qu'elle fait se voit. Le pan tombé, elles se taisent.
        const float ENTRE_DEUX_PIERRES = 0.7f;
        void Viser()
        {
            var siege = terrain.Siege; if (siege == null) return; var m = Bataille.Moyens; siege.Coup = (ou, vers) => Chutes.Frapper(ou, vers, false, 0.85f); siege.Depart = Chutes.Lancer; siege.Cadence = new Cadence { premiere = (m.TirTousLesPas - 1 + CEDE) * (double)Film.PasS, tour = m.TirTousLesPas * Film.PasS, ecart = ENTRE_DEUX_PIERRES };
            for (int i = 0; i < math.min(m.Machines.Length, siege.Machines); i++)
            {
                if (!(terrain.Pan(m.Machines[i]) is PanDeMur p)) continue; int dernier = int.MaxValue; for (int k = 0; k <= Film.Dernier && dernier == int.MaxValue; k++) if (Film.Pas(k).Place.Degats.Any(d => d.EstUnPan && d.Rang == m.Machines[i] && d.Reste <= 0)) dernier = k / m.TirTousLesPas - 1;
                siege.Viser(i, new float3(p.Milieu.x, terrain.Hauteur(p.Milieu.x, p.Milieu.y), p.Milieu.y), p.Sens, dernier);
            }
        }

        // Joue `duree` secondes de bataille ; rend ce que le film en avait.
        public double Avancer(float duree)
        {
            if (Scene == null) return 0; double joue = Scene.Avancer(duree); if (cedant >= 0 && Film.Temps >= cede) Ceder(); Tirer(); poussiere.Instant = Film.Temps; pas.Lever(Scene, terrain.Relief, Bataille.Troupes, Film.Temps, duree); pietinement.Marquer(Scene.Hommes, duree); if (Engins != null) { Engins.Montrer(duree); if (terrain.Siege != null) terrain.Siege.Montrer(Film.Temps, (float)joue); Chutes.Avancer(Film.Temps, (float)joue); } Montrer(duree); return joue;
        }

        // Ce que cet intervalle fait à la place, au moment où cela se voit : une pierre met un temps à arriver, un bélier à frapper.
        public const float CEDE = 0.42f;
        void AuPas(int k)
        {
            if (cedant >= 0) Ceder(); if (Film.Dernier <= k || Film.Pas(k + 1).Place == null) return; cedant = k + 1; cede = (k + CEDE) * (double)Film.PasS;
            foreach (var d in Film.Pas(k + 1).Place.Degats) if (d.EstUnPan && d.Reste <= 0) terrain.Place.Menacer(d.Rang); // la pierre qui l'abattra est en l'air
        }
        void Ceder() { int k = cedant; cedant = -1; terrain.Abimer(Film.Pas(k).Place, Feux(k)); if (Chutes != null) foreach (var d in Film.Pas(k).Place.Degats) if (d.EstUnPan && d.Reste > 0) Chutes.Guetter(terrain.Pan(d.Rang)); if (Engins != null) Viser(); }
        IEnumerable<int> Feux(int k) => Film.Pas(k).Faits.Where(f => f.Genre == FaitDeBataille.FEU).Select(f => f.Cible); // les lots où une maison a pris feu à ce pas

        // La lueur de chaque troupe, de 0 à 1 : celles qu'on a choisies, celle qu'on survole.
        public void Eclairer(int troupe, float lueur) => lueurs[troupe] = lueur;

        void Montrer(float duree) { var relief = terrain.Relief; Foule.Montrer(Scene.Hommes.Tous, gestes, relief, lueurs); Enseignes.Suivre(Scene, relief, lueurs, duree); Traits.Heure(Film.Temps); }

        // Un trait part de la main de qui tire, vers un point de la troupe qu'il vise.
        void Tirer()
        {
            var hommes = Scene.Hommes; if (hommes.Traits.Count == 0) return; var tous = hommes.Tous; var relief = terrain.Relief; int arbalete = Array.IndexOf(Soldats.CORPS, Soldats.ARBALETRIER);
            foreach (int i in hommes.Traits)
            {
                var h = tous[i]; var vue = Scene.Vues[h.troupe]; math.sincos(h.cap, out float s, out float c); float3 m = table[h.corps * HommesDeBataille.GESTES + (int)Mouvement.Tire].main; float3 main = new float3(h.ou.x + m.x * c + m.z * s, relief.Lire(h.ou).x + h.hauteur + m.y, h.ou.y - m.x * s + m.z * c); float2 but;
                // Dans une place, on vise un homme : ceux d'une troupe y sont sur un mur ou dans une rue, pas en rectangle.
                if (Scene.Assaut != null) { int vise = vue.cible >= 0 ? hommes.Un(vue.cible, alea.NextFloat()) : -1; if (vise < 0) continue; var v = tous[vise]; float2 ecart = alea.NextFloat2(-1.1f, 1.1f); but = v.ou + ecart; Traits.Tirer(main, new float3(but.x, relief.Lire(but).x + v.hauteur + alea.NextFloat(0.1f, 1.9f), but.y), Film.Temps, h.corps == arbalete); continue; }
                if (vue.cible >= 0 && vue.cible < Scene.Vues.Count) { var v = Scene.Vues[vue.cible]; float2 local = new float2((alea.NextFloat() + alea.NextFloat() - 1) * 0.55f * (v.front + 6), (alea.NextFloat() + alea.NextFloat() - 1) * 0.6f * (v.profondeur + 9)); but = Rangs.AuMonde(local, v.centre, v.face); } else but = h.ou + new float2(s, c) * alea.NextFloat(120, 180);
                Traits.Tirer(main, new float3(but.x, relief.Lire(but).x + alea.NextFloat(0, 0.9f), but.y), Film.Temps, h.corps == arbalete);
            }
        }

        // Les armes des deux camps, l'une sous l'autre, pour les écus et les enseignes.
        static Texture2DArray Tisser(Livree[] livrees)
        {
            var modele = livrees[0].armes; var t = new Texture2DArray(modele.width, modele.height, livrees.Length, TextureFormat.RGBA32, true, false) { name = "Armes des camps", wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Trilinear, anisoLevel = 4, hideFlags = HideFlags.DontSave }; for (int i = 0; i < livrees.Length; i++) Graphics.CopyTexture(livrees[i].armes, 0, t, i); return t;
        }

        GameObject Enfant(string nom) { var go = new GameObject(nom); go.transform.SetParent(transform, false); go.layer = gameObject.layer; return go; }
        void Congedier()
        {
            Scene?.Dispose(); Scene = null; Engins = null; Chutes = null; if (gestes.IsCreated) gestes.Dispose(); if (lueurs.IsCreated) lueurs.Dispose(); if (armes != null) Destroy(armes); foreach (Transform t in transform) Destroy(t.gameObject);
        }
        void OnDestroy() => Congedier();
    }
}
