using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Interface;
using Forge.Montagne;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;
using Random = Unity.Mathematics.Random;

namespace Forge.Bataille
{
    // Les couleurs d'un camp : celle de sa livrée, une seconde qui la fait lire, et ses armes sur une étoffe entière.
    public struct Livree { public Color robe, seconde; public Texture2D armes; }

    // Qui compose une troupe, et ce que chacun porte. Le monde ne connaît que trois armes et un nombre d'hommes : ici, un rang de piétons
    // mêle des hommes d'armes, des sergents et des gens de commune, et pas deux n'ont la même étoffe.
    public static class HabitsDeBataille
    {
        const float TROP_PRES = 26; // en dessous de cet écart, deux livrées se confondent
        static Color C(int rvb) => new Color(((rvb >> 16) & 255) / 255f, ((rvb >> 8) & 255) / 255f, (rvb & 255) / 255f);
        static readonly Color[] BURES = { C(0x6d6250), C(0x7d5f40), C(0x5d5a3a), C(0x857a68), C(0x5c5448), C(0x9a8763), C(0x6b5a4a), C(0x8c7a5e), C(0x74695a) }, LINGES = { C(0xb8ae98), C(0xa89d86), C(0xc0b7a2), C(0x9c9280) },
            CHAUSSES = { C(0x3d3a36), C(0x4a3a2c), C(0x5a5048), C(0x4a4038), C(0x5d4a34), C(0x3a3f45), C(0x64523c) },
            // Les robes des chevaux : bai, bai brun, alezan, noir, gris, isabelle.
            ROBES = { C(0x6b4226), C(0x6b4226), C(0x4a2f1f), C(0x4a2f1f), C(0x86502a), C(0x2a2320), C(0x2a2320), C(0x9a948a), C(0x77716a), C(0xa07f52) };

        // Le corps du `rang`-ième homme de sa troupe : les mieux armés devant. Une ville se garde avec ses bourgeois. `sorte` : le rang de la troupe parmi celles de son arme.
        public static int Corps(TroupeDeBataille t, int rang, int sorte, bool ville, uint hasard)
        {
            int ligne = rang / math.max(1, t.Files); float x = HommesDeBataille.Tirage(hasard, 21); string corps;
            if (t.Arme == ArmeDeTroupe.Cavaliers) corps = x < (ligne == 0 ? 0.78f : 0.42f) ? Soldats.CAVALIER : Soldats.CAVALIER_LEGER;
            else if (t.Arme == ArmeDeTroupe.Tireurs) corps = sorte % 4 == 1 ? Soldats.ARCHER : Soldats.ARBALETRIER;
            else if (t.Origine == ArmeDeTroupe.Cavaliers) corps = x < 0.7f ? Soldats.HOMME_D_ARMES : Soldats.SERGENT; // à pied sous les murs, un cavalier reste un homme d'armes
            else if (ville) corps = ligne == 0 ? x < 0.16f ? Soldats.HOMME_D_ARMES : x < 0.6f ? Soldats.SERGENT : Soldats.MILICIEN : x < 0.2f ? Soldats.SERGENT : x < 0.42f ? Soldats.VOUGIER : Soldats.MILICIEN;
            else corps = ligne == 0 ? x < 0.45f ? Soldats.HOMME_D_ARMES : Soldats.SERGENT : ligne == 1 ? x < 0.15f ? Soldats.HOMME_D_ARMES : x < 0.55f ? Soldats.SERGENT : Soldats.VOUGIER : x < 0.25f ? Soldats.SERGENT : x < 0.65f ? Soldats.VOUGIER : Soldats.MILICIEN;
            return Array.IndexOf(Soldats.CORPS, corps);
        }

        static Color Varier(Color c, ref Random r, float force)
        {
            Color.RGBToHSV(c, out float t, out float s, out float v); return Color.HSVToRGB(Mathf.Repeat(t + r.NextFloat(-0.012f, 0.012f) * force, 1), Mathf.Clamp01(s * (0.84f + r.NextFloat(-0.26f, 0.12f) * force)), Mathf.Clamp01(v * (0.96f + r.NextFloat(-0.24f, 0.2f) * force)));
        }
        static float3 T(Color c) => ((float4)FouleDeMontagne.Teinte(c)).xyz;

        // Une étoffe n'a pas l'éclat d'un émail : la laine blanche est écrue, la jaune moins vive.
        static Color Etoffe(Color c) { Color.RGBToHSV(c, out float t, out float s, out float v); if (s < 0.14f) { t = 0.11f; s = 0.13f; } return Color.HSVToRGB(t, s, Mathf.Min(v, 0.76f)); }

        // L'habit d'un homme. Une étoffe au moins dit son camp : la robe le plus souvent, sinon le chaperon.
        public static Habit Un(int corps, int camp, in Livree siennes, uint hasard, float boue)
        {
            var l = new Livree { robe = Etoffe(siennes.robe), seconde = Etoffe(siennes.seconde) };
            var r = new Random(hasard | 1); string id = Soldats.CORPS[corps]; bool monte = corps >= Soldats.PREMIER_A_CHEVAL;
            float fidele = id == Soldats.HOMME_D_ARMES || id == Soldats.CAVALIER ? 0.9f : id == Soldats.SERGENT ? 0.72f : id == Soldats.MILICIEN ? 0.4f : 0.62f; bool aSesCouleurs = r.NextFloat() < fidele;
            Color robe = aSesCouleurs ? Varier(l.robe, ref r, id == Soldats.MILICIEN ? 1.4f : 0.9f) : Varier(r.NextFloat() < 0.7f ? BURES[r.NextInt(BURES.Length)] : LINGES[r.NextInt(LINGES.Length)], ref r, 1);
            Color drap = !aSesCouleurs ? Varier(l.robe, ref r, 1) : r.NextFloat() < 0.42f ? Varier(l.seconde, ref r, 1) : Varier(r.NextFloat() < 0.5f ? BURES[r.NextInt(BURES.Length)] : l.robe, ref r, 1.2f);
            Color chausses = id == Soldats.CAVALIER_LEGER ? Varier(ROBES[r.NextInt(ROBES.Length)], ref r, 0.8f) : r.NextFloat() < 0.14f ? Varier(l.robe, ref r, 1.2f) : r.NextFloat() < 0.1f ? Varier(l.seconde, ref r, 1.2f) : Varier(CHAUSSES[r.NextInt(CHAUSSES.Length)], ref r, 1);
            return new Habit { livree = T(robe), drap = T(drap), chausses = T(chausses), armes = camp, hasard = r.NextFloat(), taille = monte ? r.NextFloat(0.96f, 1.04f) : r.NextFloat(0.94f, 1.05f), boue = math.saturate(boue * r.NextFloat(0.5f, 1.3f)) };
        }

        // ---------- Les couleurs des camps ----------

        // La livrée d'un pays d'après ses armes : la couleur de son champ, et l'autre émail de l'écu, d'ordinaire un métal.
        public static Livree Du(ArmesLues armes, string pays, Color couleur)
        {
            var l = new Livree { robe = Blasons.Livree(armes, pays, couleur), armes = Blasons.Banniere(armes, pays, couleur) }; l.seconde = MatieresCabinet.Email("argent"); if (!(armes?.De(pays) is ArmesDUnPays siennes)) return l;
            EcuLu e = siennes.Ecu; while (e.Quartiers.Count > 0) e = e.Quartiers[0]; Color robe = l.robe; foreach (string m in e.Emaux.Concat(e.Pieces.SelectMany(p => p.Emaux))) { Color c = MatieresCabinet.Email(m); if (CouleursDesPays.Ecart(c, robe) > TROP_PRES) { l.seconde = c; break; } } return l;
        }

        // Deux armées qui portent la même couleur ne se liraient pas : la seconde passe sa seconde étoffe devant, ou prend le noir. Ses armes ne changent pas.
        public static void Distinguer(in Livree garde, ref Livree change)
        {
            if (CouleursDesPays.Ecart(garde.robe, change.robe) > TROP_PRES) return; (change.robe, change.seconde) = (change.seconde, change.robe); if (CouleursDesPays.Ecart(garde.robe, change.robe) > TROP_PRES && CouleursDesPays.Ecart(garde.seconde, change.robe) > TROP_PRES / 2) return; change.robe = MatieresCabinet.Email("sable");
        }
    }
}
