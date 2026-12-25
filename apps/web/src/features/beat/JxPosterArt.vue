<script setup lang="ts">
defineProps<{ activeShot: number }>()
</script>

<template>
  <div class="jx-shots" id="jxShots">
<!-- Shot 01 · 落日海岸 -->
              <div class="jx-shot" :class="{ 'is-active': activeShot === 0 }" data-shot="0">
                <svg viewBox="0 0 400 400" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
                  <defs>
                    <linearGradient id="jxS1Sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#14163f"/><stop offset=".3" stop-color="#4b2978"/><stop offset=".57" stop-color="#d54a79"/><stop offset=".76" stop-color="#ff9063"/><stop offset="1" stop-color="#ffd991"/></linearGradient>
                    <radialGradient id="jxS1Sun" cx="50%" cy="44%" r="58%"><stop offset="0" stop-color="#fffbd9"/><stop offset=".46" stop-color="#ffd16c"/><stop offset="1" stop-color="#ff7958"/></radialGradient>
                    <radialGradient id="jxS1Glow"><stop offset="0" stop-color="#ffb46b" stop-opacity=".78"/><stop offset=".5" stop-color="#ff8568" stop-opacity=".25"/><stop offset="1" stop-color="#ff8568" stop-opacity="0"/></radialGradient>
                    <linearGradient id="jxS1Sea" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d15782"/><stop offset=".3" stop-color="#6d337a"/><stop offset="1" stop-color="#0e1230"/></linearGradient>
                    <linearGradient id="jxS1Cliff" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2a1b4d"/><stop offset="1" stop-color="#080a1d"/></linearGradient>
                  </defs>
                  <rect width="400" height="400" fill="url(#jxS1Sky)"/>
                  <g fill="#ffe9c4">
                    <circle cx="62" cy="44" r="1.1" opacity=".75"/><circle cx="108" cy="76" r=".8" opacity=".55"/><circle cx="155" cy="34" r="1.2" opacity=".8"/><circle cx="202" cy="62" r=".8" opacity=".55"/><circle cx="304" cy="48" r="1.1" opacity=".7"/><circle cx="345" cy="86" r=".75" opacity=".5"/><circle cx="28" cy="96" r=".8" opacity=".48"/><circle cx="275" cy="30" r=".7" opacity=".6"/>
                  </g>
                  <circle cx="242" cy="166" r="125" fill="url(#jxS1Glow)"/>
                  <circle cx="242" cy="166" r="61" fill="url(#jxS1Sun)"/>
                  <path d="M22 122c36-16 76-10 109 0 24-8 58-6 82 5-63 11-131 12-191-5z" fill="#ffb7a3" opacity=".27"/>
                  <path d="M234 108c32-10 72-4 106 7-32 5-75 6-106-7z" fill="#ffe0bd" opacity=".34"/>
                  <path d="M168 146q8-8 16 0q8-8 16 0z M292 132q6-6 12 0q6-6 12 0z" fill="none" stroke="#341f4d" stroke-width="2.2" stroke-linecap="round" opacity=".78"/>
                  <rect x="0" y="229" width="400" height="171" fill="url(#jxS1Sea)"/>
                  <ellipse cx="242" cy="232" rx="93" ry="10" fill="#ffd289" opacity=".45"/>
                  <g fill="#ffd189">
                    <rect x="227" y="242" width="30" height="3" rx="1.5" opacity=".78"/><rect x="219" y="250" width="46" height="3.5" rx="1.7" opacity=".65"/><rect x="232" y="260" width="23" height="3" rx="1.5" opacity=".55"/><rect x="211" y="268" width="62" height="3.5" rx="1.7" opacity=".47"/><rect x="224" y="279" width="36" height="3" rx="1.5" opacity=".4"/><rect x="198" y="292" width="89" height="4" rx="2" opacity=".28"/><rect x="222" y="307" width="40" height="3" rx="1.5" opacity=".25"/><rect x="206" y="324" width="72" height="4" rx="2" opacity=".16"/>
                  </g>
                  <path d="M0 240l45-15 30-18 30 14 40-21 43 34z" fill="#4b286d" opacity=".82"/>
                  <path d="M400 238v-59c-25 1-44 22-70 32-26 10-49 14-77 27z" fill="#281b50"/>
                  <path d="M0 400V160c23 5 43 23 64 46 22 18 38 41 62 53 20 9 39 33 53 60 14 29 23 52 35 81z" fill="url(#jxS1Cliff)"/>
                  <path d="M0 160c23 5 43 23 64 46 22 18 38 41 62 53 15 7 30 21 42 38" fill="none" stroke="#ffb977" stroke-opacity=".3" stroke-width="1.6"/>
                  <g stroke="#16102e" stroke-width="2.2" stroke-linecap="round" opacity=".8">
                    <path d="M45 238q-3-26-18-43M45 238q1-31 12-55M45 238q-9-28-30-37M50 238q11-30 34-42M50 238q14-20 36-25"/>
                  </g>
                  <path d="M400 400V303c-21 3-38 26-51 50-11 22-23 34-36 47z" fill="#100e2a"/>
                  <g fill="#ffdfaa" opacity=".58"><circle cx="92" cy="270" r="1.3"/><circle cx="132" cy="306" r=".9"/><circle cx="165" cy="342" r="1.2"/><circle cx="118" cy="350" r=".8"/></g>
                </svg>
              </div>

              <!-- Shot 02 · 霓虹雨夜 -->
              <div class="jx-shot" :class="{ 'is-active': activeShot === 1 }" data-shot="1">
                <svg viewBox="0 0 400 400" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
                  <defs>
                    <linearGradient id="jxS2Sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#060a25"/><stop offset=".4" stop-color="#161151"/><stop offset=".72" stop-color="#422078"/><stop offset="1" stop-color="#d63f91"/></linearGradient>
                    <radialGradient id="jxS2Sun" cx="50%" cy="35%" r="65%"><stop offset="0" stop-color="#fff1bf"/><stop offset=".38" stop-color="#ff9c89"/><stop offset="1" stop-color="#ff3e9e"/></radialGradient>
                    <radialGradient id="jxS2Glow"><stop offset="0" stop-color="#ff58bf" stop-opacity=".65"/><stop offset=".55" stop-color="#7b4cff" stop-opacity=".2"/><stop offset="1" stop-color="#7b4cff" stop-opacity="0"/></radialGradient>
                    <linearGradient id="jxS2Road" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#241858"/><stop offset=".38" stop-color="#13113b"/><stop offset="1" stop-color="#070819"/></linearGradient>
                    <linearGradient id="jxS2Tower" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#241b6c"/><stop offset="1" stop-color="#0b0b2a"/></linearGradient>
                    <filter id="jxS2Blur" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="3.5"/></filter>
                  </defs>
                  <rect width="400" height="400" fill="url(#jxS2Sky)"/>
                  <g fill="#d9e6ff"><circle cx="36" cy="45" r="1" opacity=".72"/><circle cx="88" cy="64" r=".8" opacity=".5"/><circle cx="142" cy="34" r="1.1" opacity=".75"/><circle cx="192" cy="72" r=".8" opacity=".48"/><circle cx="326" cy="40" r="1.2" opacity=".7"/><circle cx="358" cy="88" r=".8" opacity=".5"/><circle cx="116" cy="104" r=".8" opacity=".45"/></g>
                  <circle cx="280" cy="116" r="104" fill="url(#jxS2Glow)"/>
                  <circle cx="280" cy="116" r="43" fill="url(#jxS2Sun)"/>
                  <g fill="#5c217e" opacity=".92"><rect x="247" y="128" width="66" height="3" rx="1.5"/><rect x="243" y="137" width="74" height="3.6" rx="1.8"/><rect x="249" y="147" width="62" height="4.2" rx="2.1"/><rect x="257" y="158" width="46" height="5" rx="2.5"/></g>
                  <g fill="#181451"><rect x="8" y="220" width="35" height="180"/><rect x="48" y="197" width="42" height="203"/><rect x="96" y="178" width="38" height="222"/><rect x="176" y="190" width="38" height="210"/><rect x="218" y="170" width="46" height="230"/><rect x="270" y="204" width="42" height="196"/><rect x="316" y="186" width="38" height="214"/><rect x="358" y="214" width="38" height="186"/></g>
                  <g fill="#0c0b2b"><rect x="29" y="222" width="44" height="178"/><rect x="112" y="163" width="34" height="237"/><rect x="149" y="215" width="50" height="185"/><rect x="205" y="204" width="38" height="196"/><rect x="292" y="187" width="38" height="213"/><rect x="345" y="227" width="40" height="173"/></g>
                  <g fill="#37dff5" opacity=".8"><rect x="39" y="238" width="6" height="3"/><rect x="53" y="238" width="6" height="3"/><rect x="39" y="252" width="6" height="3"/><rect x="68" y="278" width="5" height="3"/><rect x="119" y="189" width="4" height="5"/><rect x="131" y="189" width="4" height="5"/><rect x="119" y="207" width="4" height="5"/><rect x="159" y="237" width="5" height="3"/><rect x="176" y="249" width="5" height="3"/><rect x="215" y="226" width="4" height="4"/><rect x="227" y="240" width="4" height="4"/><rect x="304" y="215" width="5" height="4"/><rect x="316" y="232" width="5" height="4"/><rect x="304" y="247" width="5" height="4"/></g>
                  <g fill="#ff65c8" opacity=".82"><rect x="81" y="221" width="5" height="4"/><rect x="64" y="249" width="5" height="4"/><rect x="136" y="232" width="5" height="3"/><rect x="181" y="269" width="4" height="4"/><rect x="237" y="216" width="4" height="4"/><rect x="237" y="251" width="4" height="4"/><rect x="319" y="194" width="5" height="4"/><rect x="365" y="248" width="4" height="4"/><rect x="371" y="281" width="4" height="4"/></g>
                  <rect x="60" y="226" width="5" height="58" rx="2.5" fill="#ff4bc5" filter="url(#jxS2Blur)" opacity=".85"/>
                  <rect x="60" y="226" width="3.6" height="58" rx="1.8" fill="#ffa6e5"/>
                  <rect x="328" y="205" width="48" height="3.6" rx="1.8" fill="#3de5ff" filter="url(#jxS2Blur)" opacity=".8"/>
                  <rect x="328" y="205" width="48" height="2.6" rx="1.3" fill="#b5fbff"/>
                  <circle cx="329" cy="242" r="14" fill="none" stroke="#3de5ff" stroke-width="2.7" opacity=".95"/>
                  <path d="M322 242h14M329 235v14" stroke="#3de5ff" stroke-width="2.4" stroke-linecap="round" opacity=".9"/>
                  <path d="M165 400v-145h70v145z" fill="url(#jxS2Road)"/>
                  <g opacity=".5">
                    <path d="M191 264h18l49 136h-35z" fill="#ff4fc4"/><path d="M199 274h5l26 126h-14z" fill="#3ddff7" opacity=".55"/>
                  </g>
                  <path d="M200 322v24M200 354v28" stroke="#ffe3ad" stroke-width="2.4" stroke-linecap="round" opacity=".72"/>
                  <g stroke="#b8d8ff" stroke-width=".75" stroke-linecap="round" opacity=".25">
                    <path d="M30 22l-12 42M78 88l-10 35M136 16l-11 36M186 110l-9 30M242 18l-10 33M304 158l-9 28M362 16l-11 38M382 178l-8 27M24 250l-8 26M368 274l-8 28M112 24l-9 28M216 86l-7 22"/>
                  </g>
                </svg>
              </div>

              <!-- Shot 03 · 山野晨雾 -->
              <div class="jx-shot" :class="{ 'is-active': activeShot === 2 }" data-shot="2">
                <svg viewBox="0 0 400 400" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
                  <defs>
                    <linearGradient id="jxS3Sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d7fff5"/><stop offset=".38" stop-color="#9be6dd"/><stop offset=".74" stop-color="#75c4c1"/><stop offset="1" stop-color="#4c9fa8"/></linearGradient>
                    <radialGradient id="jxS3Sun"><stop offset="0" stop-color="#fffef0"/><stop offset=".55" stop-color="#fff4bf" stop-opacity=".9"/><stop offset="1" stop-color="#fff4bf" stop-opacity="0"/></radialGradient>
                    <linearGradient id="jxS3Mist" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".48" stop-color="#fff" stop-opacity=".62"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
                    <linearGradient id="jxS3Lake" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#59b6bd"/><stop offset=".5" stop-color="#2c8298"/><stop offset="1" stop-color="#0c435b"/></linearGradient>
                    <linearGradient id="jxS3Hill" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#144a58"/><stop offset="1" stop-color="#082332"/></linearGradient>
                  </defs>
                  <rect width="400" height="400" fill="url(#jxS3Sky)"/>
                  <circle cx="286" cy="104" r="68" fill="url(#jxS3Sun)"/>
                  <circle cx="286" cy="104" r="26" fill="#fffbe0" opacity=".95"/>
                  <g fill="none" stroke="#2e6770" stroke-width="2" stroke-linecap="round" opacity=".62"><path d="M167 112q8-8 16 0q8-8 16 0"/><path d="M207 95q6-6 12 0q6-6 12 0"/><path d="M136 88q5-5 10 0q5-5 10 0"/></g>
                  <path d="M0 238l39-33 29 14 45-62 43 51 26-14 38 32 37-48 33 35 30-27 40 37 40-24v151H0z" fill="#7dc9c5" opacity=".62"/>
                  <path d="M0 264l34-20 43 9 40-40 39 29 37-36 41 40 37-18 46 24 34-28 49 22v67H0z" fill="#4d9fa6" opacity=".84"/>
                  <ellipse cx="185" cy="241" rx="178" ry="12" fill="url(#jxS3Mist)"/>
                  <path d="M0 293l44-37 35 20 42-52 46 39 29-21 46 38 39-45 45 51 27-12 47-30v101H0z" fill="#2d7e8d"/>
                  <ellipse cx="256" cy="271" rx="164" ry="9" fill="url(#jxS3Mist)" opacity=".8"/>
                  <rect x="0" y="302" width="400" height="98" fill="url(#jxS3Lake)"/>
                  <g fill="#d6fff4" opacity=".33"><rect x="258" y="312" width="55" height="2.2" rx="1.1"/><rect x="271" y="322" width="30" height="2" rx="1"/><rect x="238" y="334" width="72" height="2.2" rx="1.1"/><rect x="262" y="347" width="30" height="2" rx="1"/><rect x="39" y="327" width="58" height="2" rx="1"/><rect x="52" y="344" width="40" height="1.8" rx=".9"/></g>
                  <path d="M0 400V292c37 3 69 22 99 40 35 15 57 38 91 54 9 4 18 9 25 14z" fill="url(#jxS3Hill)"/>
                  <g fill="#082a35">
                    <path d="M26 323l-17 39h12l-9 21h28l-9-21h12z"/><path d="M69 303l-21 47h15l-12 28h36l-12-28h15z"/><path d="M111 334l-14 32h10l-8 19h24l-8-19h10z"/><path d="M328 343l-12 29h9l-8 16h22l-8-16h9z"/><path d="M366 319l-16 36h11l-9 23h28l-9-23h11z"/>
                  </g>
                  <g fill="#fff" opacity=".3"><circle cx="78" cy="112" r="1.2"/><circle cx="103" cy="176" r=".9"/><circle cx="213" cy="144" r="1.1"/><circle cx="339" cy="188" r="1"/><circle cx="156" cy="216" r=".8"/></g>
                </svg>
              </div>

              <!-- Shot 04 · 流金沙漠 -->
              <div class="jx-shot" :class="{ 'is-active': activeShot === 3 }" data-shot="3">
                <svg viewBox="0 0 400 400" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
                  <defs>
                    <linearGradient id="jxS4Sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1d1448"/><stop offset=".28" stop-color="#48216e"/><stop offset=".55" stop-color="#a73c76"/><stop offset=".75" stop-color="#ef6875"/><stop offset="1" stop-color="#ffc17c"/></linearGradient>
                    <radialGradient id="jxS4Sun"><stop offset="0" stop-color="#fffbd7"/><stop offset=".42" stop-color="#ffd47c"/><stop offset="1" stop-color="#ff9166"/></radialGradient>
                    <radialGradient id="jxS4Glow"><stop offset="0" stop-color="#ffd083" stop-opacity=".65"/><stop offset=".55" stop-color="#ff8d79" stop-opacity=".2"/><stop offset="1" stop-color="#ff8d79" stop-opacity="0"/></radialGradient>
                    <linearGradient id="jxS4Dune1" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#e47777"/><stop offset="1" stop-color="#a2376b"/></linearGradient>
                    <linearGradient id="jxS4Dune2" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#a93b70"/><stop offset="1" stop-color="#5b2367"/></linearGradient>
                    <linearGradient id="jxS4Dune3" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#5b2368"/><stop offset="1" stop-color="#1b1037"/></linearGradient>
                  </defs>
                  <rect width="400" height="400" fill="url(#jxS4Sky)"/>
                  <g fill="#fff0d8"><circle cx="42" cy="45" r="1.1" opacity=".75"/><circle cx="94" cy="78" r=".8" opacity=".5"/><circle cx="148" cy="36" r="1.1" opacity=".72"/><circle cx="202" cy="68" r=".75" opacity=".5"/><circle cx="318" cy="32" r="1.1" opacity=".72"/><circle cx="360" cy="72" r=".8" opacity=".55"/><circle cx="75" cy="126" r=".75" opacity=".46"/></g>
                  <circle cx="232" cy="177" r="126" fill="url(#jxS4Glow)"/>
                  <circle cx="232" cy="177" r="72" fill="url(#jxS4Sun)"/>
                  <path d="M24 150c43-15 94-13 135 2 24-5 52-3 74 4-71 11-147 12-209-6z" fill="#ffbfa3" opacity=".24"/>
                  <path d="M250 134c35-8 78-2 115 9-41 3-82 3-115-9z" fill="#ffe0b0" opacity=".32"/>
                  <path d="M142 124q6-6 12 0q6-6 12 0M301 111q5-5 10 0q5-5 10 0" fill="none" stroke="#4b215e" stroke-width="2" stroke-linecap="round" opacity=".65"/>
                  <path d="M0 259c54-33 116-39 181-12 67-7 137-17 219 13v140H0z" fill="url(#jxS4Dune1)"/>
                  <path d="M0 259c54-33 116-39 181-12" fill="none" stroke="#ffc28b" stroke-width="1.6" opacity=".55"/>
                  <path d="M0 309c74-49 170-37 230-2 56 23 112 8 170-16v109H0z" fill="url(#jxS4Dune2)"/>
                  <path d="M0 309c74-49 170-37 230-2" fill="none" stroke="#ffb27f" stroke-width="1.5" opacity=".34"/>
                  <path d="M0 400V336c53-27 114-29 178-2 75 19 147-25 222-16v82z" fill="url(#jxS4Dune3)"/>
                  <path d="M0 336c53-27 114-29 178-2 75 19 147-25 222-16" fill="none" stroke="#e897aa" stroke-width="1.4" opacity=".3"/>
                  <g stroke="#ffd391" stroke-width="1.6" stroke-linecap="round" opacity=".42"><path d="M22 363c58-27 117-24 174-4"/><path d="M286 358c32-15 65-18 106-10"/></g>
                  <g fill="#ffd899" opacity=".55"><circle cx="59" cy="283" r="1"/><circle cx="88" cy="313" r=".8"/><circle cx="201" cy="327" r="1"/><circle cx="322" cy="305" r=".9"/><circle cx="342" cy="341" r=".75"/></g>
                </svg>
              </div>
            </div>
</template>
