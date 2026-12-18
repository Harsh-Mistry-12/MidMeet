(() => {
  const PALETTE = [
    "#ef4444", "#3b82f6", "#10b981", "#f59e0b", "#8b5cf6",
    "#ec4899", "#06b6d4", "#f97316", "#6366f1", "#14b8a6",
  ];

  const DEFAULT_PREFS = () => ({
    budget: "",
    place_types: [],
    seating: [],
    ambience: [],
    occasion: "",
    open_now: false,
  });

  const FALLBACK_PREF_CATALOG = {
    place_types: [
      { id: "cafe", label: "Cafe & Bakery" },
      { id: "restaurant", label: "Restaurant" },
      { id: "rooftop", label: "Rooftop" },
      { id: "bar", label: "Bar & Lounge" },
      { id: "dessert", label: "Dessert & Ice Cream" },
      { id: "park", label: "Park & Garden" },
      { id: "games", label: "Games & Bowling" },
      { id: "coworking", label: "Work & Study" },
    ],
    seating: [
      { id: "outdoor", label: "Outdoor / Patio" },
      { id: "indoor_cozy", label: "Cozy Indoor" },
      { id: "group_tables", label: "Big Group Tables" },
      { id: "private", label: "Private Room / Booth" },
      { id: "wifi_work", label: "Wi-Fi & Outlets" },
    ],
    ambience: [
      { id: "quiet", label: "Quiet & Chill" },
      { id: "lively", label: "Lively & Social" },
      { id: "romantic", label: "Romantic" },
      { id: "aesthetic", label: "Aesthetic / Trendy" },
      { id: "family", label: "Family-Friendly" },
      { id: "live_music", label: "Live Music" },
    ],
    occasions: [
      { id: "casual", label: "Casual Catch-up" },
      { id: "birthday", label: "Birthday / Party" },
      { id: "first_date", label: "Date / Anniversary" },
      { id: "brunch", label: "Brunch / Breakfast" },
      { id: "team_sync", label: "Team / Study Sync" },
      { id: "late_night", label: "Late Night" },
    ],
  };

  const state = {
    roomId: null,
    title: "Group Meetup",
    participants: [],
    myParticipantId: null,
    editingParticipantId: null,
    pendingSelfName: null,
    vibes: [],
    prefCatalog: FALLBACK_PREF_CATALOG,
    vibeId: "talk",
    customQuery: "",
    preferences: DEFAULT_PREFS(),
    fairnessMode: "balanced",
    discovery: null,
    placeNameCache: {},
    selectedPlaceId: null,
    votes: {},
    votePlaces: {},
    voterName: localStorage.getItem("lms_user_name") || localStorage.getItem("lms_voter_name") || "Guest",
    mapPickActive: false,
    mobileView: "plan",
    theme: localStorage.getItem("lms_theme") || "light",
  };

  const FAIRNESS_HINTS = {
    balanced: "Balances everyone's travel time while keeping max rides reasonable.",
    min_total: "Picks the neighborhood that minimizes combined travel across the whole group.",
    min_max: "Protects whoever is traveling farthest so nobody gets stuck with a long trip.",
  };

  const ICONS = {
    sun: `<svg class="ui-icon" viewBox="0 0 20 20" fill="none" aria-hidden="true"><circle cx="10" cy="10" r="3.6" stroke="currentColor" stroke-width="1.8"/><path d="M10 2.2v1.9M10 15.9v1.9M2.2 10h1.9M15.9 10h1.9M4.5 4.5l1.3 1.3M14.2 14.2l1.3 1.3M15.5 4.5l-1.3 1.3M5.8 14.2l-1.3 1.3" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>`,
    moon: `<svg class="ui-icon" viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M16.2 12.6A6.8 6.8 0 017.4 3.8a6.8 6.8 0 108.8 8.8Z" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg>`,
    close: `<svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M4.5 4.5l7 7m0-7l-7 7" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>`,
    edit: `<svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M11.6 2.4a1.4 1.4 0 012 2L5.4 12.6l-2.9.8.8-2.9 8.3-8.1Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/></svg>`,
    target: `<svg class="ui-icon" viewBox="0 0 20 20" fill="none" aria-hidden="true"><circle cx="10" cy="10" r="6.8" stroke="currentColor" stroke-width="1.8"/><circle cx="10" cy="10" r="2.6" fill="currentColor"/></svg>`,
    clock: `<svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true"><circle cx="8" cy="8" r="6" stroke="currentColor" stroke-width="1.5"/><path d="M8 4.8V8l2.2 1.4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>`,
    thumb: `<svg width="13" height="13" viewBox="0 0 18 18" fill="none" aria-hidden="true"><path d="M5.5 8.5V15H3.2a1 1 0 01-1-1V9.5a1 1 0 011-1h2.3Zm0 0l2.3-5.1a1.3 1.3 0 012.4.7v2.4h3.5a1.5 1.5 0 011.5 1.8l-.8 4.8a1.8 1.8 0 01-1.8 1.5H5.5" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
    external: `<svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M6 3.5h6.5V10m0-6.5L5.5 10.5" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
    spark: `<svg class="ui-icon" viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M10 2.5l1.9 4.7 4.7 1.9-4.7 1.9-1.9 4.7-1.9-4.7-4.7-1.9 4.7-1.9L10 2.5Z" fill="currentColor"/></svg>`,
    star: `<svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M10 2.4l2.1 5 5.3.5-4 3.5 1.2 5.2L10 13.8l-4.6 2.8 1.2-5.2-4-3.5 5.3-.5L10 2.4Z" fill="currentColor"/></svg>`,
    starSm: `<svg class="rating-star-icon" viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M10 2.4l2.1 5 5.3.5-4 3.5 1.2 5.2L10 13.8l-4.6 2.8 1.2-5.2-4-3.5 5.3-.5L10 2.4Z" fill="currentColor"/></svg>`,
  };

  const VIBE_ICONS = {
    talk: `<svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M4.5 7.5h8.8v4.3a4.4 4.4 0 01-8.8 0V7.5Zm8.8 1.2h1.5a1.9 1.9 0 010 3.8h-1.5M4 15.8h9.8" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
    food: `<svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M6.2 3.5v5.2m-2-5.2v3.3a2 2 0 004 0V3.5m-2 5.2v7.8M13.8 3.5v13m0-13c1.7 0 2.5 1.6 2.5 3.6 0 1.7-.8 3-2.5 3" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
    date: `<svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M10 16.2s-5.8-3.6-5.8-7.8A3.3 3.3 0 0110 6.2a3.3 3.3 0 015.8 2.2c0 4.2-5.8 7.8-5.8 7.8Z" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/></svg>`,
    play: `<svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><rect x="3.5" y="3.5" width="13" height="13" rx="3.2" stroke="currentColor" stroke-width="1.7"/><circle cx="7.4" cy="7.4" r="1.1" fill="currentColor"/><circle cx="12.6" cy="12.6" r="1.1" fill="currentColor"/><circle cx="10" cy="10" r="1.1" fill="currentColor"/></svg>`,
    pro: `<svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><rect x="3.2" y="6" width="13.6" height="10" rx="2.2" stroke="currentColor" stroke-width="1.7"/><path d="M7.4 6V4.6a1.4 1.4 0 011.4-1.4h2.4a1.4 1.4 0 011.4 1.4V6" stroke="currentColor" stroke-width="1.7"/></svg>`,
    explore: `<svg viewBox="0 0 20 20" fill="none" aria-hidden="true"><circle cx="10" cy="10" r="6.8" stroke="currentColor" stroke-width="1.7"/><path d="M12.8 7.2l-1.5 4.1-4.1 1.5 1.5-4.1 4.1-1.5Z" fill="currentColor"/></svg>`,
  };

  // DOM refs
  const el = {
    creativeLoader: document.getElementById("creativeLoader"),
    loaderStage: document.getElementById("loaderStage"),
    loaderStatusText: document.getElementById("loaderStatusText"),
    skipLoaderBtn: document.getElementById("skipLoaderBtn"),
    replayIntroBtn: document.getElementById("replayIntroBtn"),
    appShell: document.getElementById("appShell"),
    roomBanner: document.getElementById("roomBanner"),
    roomTitleInput: document.getElementById("roomTitleInput"),
    roomCodeBadge: document.getElementById("roomCodeBadge"),
    voterIdentityText: document.getElementById("voterIdentityText"),
    changeVoterBtn: document.getElementById("changeVoterBtn"),
    closeRoomBtn: document.getElementById("closeRoomBtn"),
    shareRoomBtn: document.getElementById("shareRoomBtn"),
    shareBtnText: document.getElementById("shareBtnText"),
    themeToggleBtn: document.getElementById("themeToggleBtn"),
    personNameInput: document.getElementById("personNameInput"),
    locationSearchInput: document.getElementById("locationSearchInput"),
    geocodeDropdown: document.getElementById("geocodeDropdown"),
    useMyLocationBtn: document.getElementById("useMyLocationBtn"),
    toggleMapPickBtn: document.getElementById("toggleMapPickBtn"),
    cancelMapPickBtn: document.getElementById("cancelMapPickBtn"),
    mapOverlayBanner: document.getElementById("mapOverlayBanner"),
    mapPickBannerText: document.getElementById("mapPickBannerText"),
    mapPickNamePreview: document.getElementById("mapPickNamePreview"),
    mapWelcomeHint: document.getElementById("mapWelcomeHint"),
    mapDiscoverOverlay: document.getElementById("mapDiscoverOverlay"),
    mapDiscoverText: document.getElementById("mapDiscoverText"),
    mapSearchScanner: document.getElementById("mapSearchScanner"),
    participantsList: document.getElementById("participantsList"),
    participantCount: document.getElementById("participantCount"),
    emptyParticipantsMsg: document.getElementById("emptyParticipantsMsg"),
    vibesGrid: document.getElementById("vibesGrid"),
    customQueryInput: document.getElementById("customQueryInput"),
    budgetGroup: document.getElementById("budgetGroup"),
    openNowToggle: document.getElementById("openNowToggle"),
    clearPrefsBtn: document.getElementById("clearPrefsBtn"),
    prefsCountBadge: document.getElementById("prefsCountBadge"),
    placeTypesGroup: document.getElementById("placeTypesGroup"),
    seatingGroup: document.getElementById("seatingGroup"),
    ambienceGroup: document.getElementById("ambienceGroup"),
    occasionGroup: document.getElementById("occasionGroup"),
    fairnessModeGroup: document.getElementById("fairnessModeGroup"),
    fairnessHint: document.getElementById("fairnessHint"),
    findSpotsBtn: document.getElementById("findSpotsBtn"),
    topbarSupportLink: document.getElementById("topbarSupportLink"),
    supportCard: document.getElementById("supportCard"),
    supportLink: document.getElementById("supportLink"),
    placesCountBadge: document.getElementById("placesCountBadge"),
    centerSummary: document.getElementById("centerSummary"),
    resultsWarning: document.getElementById("resultsWarning"),
    placesList: document.getElementById("placesList"),
    voteLeaderboard: document.getElementById("voteLeaderboard"),
    leaderboardTotalBadge: document.getElementById("leaderboardTotalBadge"),
    leaderboardList: document.getElementById("leaderboardList"),
    mobileTabBar: document.getElementById("mobileTabBar"),
    mobilePlanBadge: document.getElementById("mobilePlanBadge"),
    mobileSpotsBadge: document.getElementById("mobileSpotsBadge"),
    onboardingModal: document.getElementById("onboardingModal"),
    onboardTitle: document.getElementById("onboardTitle"),
    onboardSubtitle: document.getElementById("onboardSubtitle"),
    onboardingForm: document.getElementById("onboardingForm"),
    onboardNameInput: document.getElementById("onboardNameInput"),
    onboardRetryGpsBtn: document.getElementById("onboardRetryGpsBtn"),
    onboardGeoStatus: document.getElementById("onboardGeoStatus"),
    onboardGeoStatusText: document.getElementById("onboardGeoStatusText"),
    onboardLocationInput: document.getElementById("onboardLocationInput"),
    onboardGeocodeDropdown: document.getElementById("onboardGeocodeDropdown"),
    onboardPickOnMapBtn: document.getElementById("onboardPickOnMapBtn"),
    onboardErrorMsg: document.getElementById("onboardErrorMsg"),
    onboardSkipBtn: document.getElementById("onboardSkipBtn"),
    onboardSubmitBtn: document.getElementById("onboardSubmitBtn"),
    dragConfirmModal: document.getElementById("dragConfirmModal"),
    dragConfirmTitle: document.getElementById("dragConfirmTitle"),
    dragConfirmText: document.getElementById("dragConfirmText"),
    dragConfirmCancelBtn: document.getElementById("dragConfirmCancelBtn"),
    dragConfirmOkBtn: document.getElementById("dragConfirmOkBtn"),
    toast: document.getElementById("toast"),
  };

  // Creative 3D Loader Controller
  const LOADER_PHRASES = [
    "Spinning up your meeting map...",
    "Curating cool spots in the middle...",
    "Ready to meet somewhere!",
  ];
  let loaderPhraseTimer = null;
  let loaderAutoHideTimer = null;
  let loaderCleanupTimer = null;
  let afterLoaderCallback = null;
  let loaderDismissed = false;

  function dismissCreativeLoader() {
    clearInterval(loaderPhraseTimer);
    clearTimeout(loaderAutoHideTimer);
    clearTimeout(loaderCleanupTimer);
    loaderDismissed = true;
    if (el.creativeLoader) {
      el.creativeLoader.classList.add("is-exiting");
      loaderCleanupTimer = setTimeout(() => {
        el.creativeLoader?.classList.add("hidden");
      }, 480);
    }
    if (el.appShell) {
      el.appShell.classList.add("is-revealed");
    }
    if (afterLoaderCallback) {
      const cb = afterLoaderCallback;
      afterLoaderCallback = null;
      cb();
    }
  }

  function startCreativeLoader(durationMs = 1750) {
    loaderDismissed = false;
    if (!el.creativeLoader) {
      el.appShell?.classList.add("is-revealed");
      return;
    }
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    clearInterval(loaderPhraseTimer);
    clearTimeout(loaderAutoHideTimer);
    clearTimeout(loaderCleanupTimer);

    el.creativeLoader.classList.remove("hidden");
    requestAnimationFrame(() => {
      el.creativeLoader?.classList.remove("is-exiting");
    });
    let phraseIdx = 0;
    if (el.loaderStatusText) {
      el.loaderStatusText.textContent = LOADER_PHRASES[0];
      loaderPhraseTimer = setInterval(() => {
        phraseIdx = Math.min(phraseIdx + 1, LOADER_PHRASES.length - 1);
        el.loaderStatusText.textContent = LOADER_PHRASES[phraseIdx];
      }, Math.max(450, Math.floor(durationMs / 3)));
    }

    loaderAutoHideTimer = setTimeout(dismissCreativeLoader, reduced ? 220 : durationMs);
  }

  if (el.creativeLoader) {
    const centerWrap = el.creativeLoader.querySelector(".loader-center-wrap");
    const orbitShapes = el.creativeLoader.querySelector(".orbit-shapes");
    let parallaxRaf = 0;
    let targetX = 0;
    let targetY = 0;

    el.creativeLoader.addEventListener("pointermove", (ev) => {
      if (el.creativeLoader.classList.contains("is-exiting")) return;
      targetX = (ev.clientX / window.innerWidth - 0.5) * 2;
      targetY = (ev.clientY / window.innerHeight - 0.5) * 2;
      if (parallaxRaf) return;
      parallaxRaf = requestAnimationFrame(() => {
        parallaxRaf = 0;
        if (centerWrap) {
          centerWrap.style.transform = `translate3d(${(targetX * 8).toFixed(1)}px, ${(targetY * 6).toFixed(1)}px, 0)`;
        }
        if (orbitShapes) {
          orbitShapes.style.transform = `translate3d(${(-targetX * 14).toFixed(1)}px, ${(-targetY * 10).toFixed(1)}px, 0)`;
        }
      });
    });
  }

  const DARK_GMAP_STYLES = [
    { elementType: "geometry", stylers: [{ color: "#1d2c4d" }] },
    { elementType: "labels.text.fill", stylers: [{ color: "#8ec3b9" }] },
    { elementType: "labels.text.stroke", stylers: [{ color: "#1a3646" }] },
    { featureType: "administrative.country", elementType: "geometry.stroke", stylers: [{ color: "#4b6878" }] },
    { featureType: "landscape.man_made", elementType: "geometry.stroke", stylers: [{ color: "#334e87" }] },
    { featureType: "landscape.natural", elementType: "geometry", stylers: [{ color: "#023e58" }] },
    { featureType: "poi", elementType: "geometry", stylers: [{ color: "#283d6a" }] },
    { featureType: "poi", elementType: "labels.text.fill", stylers: [{ color: "#6f9ba5" }] },
    { featureType: "poi.park", elementType: "geometry.fill", stylers: [{ color: "#023e58" }] },
    { featureType: "road", elementType: "geometry", stylers: [{ color: "#304a7d" }] },
    { featureType: "road", elementType: "labels.text.fill", stylers: [{ color: "#98a5be" }] },
    { featureType: "road.highway", elementType: "geometry", stylers: [{ color: "#2c6675" }] },
    { featureType: "transit", elementType: "labels.text.fill", stylers: [{ color: "#98a5be" }] },
    { featureType: "water", elementType: "geometry", stylers: [{ color: "#0e1626" }] },
    { featureType: "water", elementType: "labels.text.fill", stylers: [{ color: "#4e6d70" }] },
  ];

  // Unified Map Adapter (Google Maps JS API or Leaflet/OSM fallback)
  let mapEngine = "leaflet"; // "google" | "leaflet"
  let leafletMap = null;
  let leafletLayers = null;
  let leafletTileLayer = null;
  let gmap = null;
  let gmapOverlays = [];
  let gmapInfoWindow = null;
  let lineAnimRaf = 0;
  let lineAnimRunId = 0;
  let searchAnimRaf = 0;
  let searchAnimRunId = 0;
  let gmapSearchOverlays = [];

  function approxHaversineMeters(lat1, lon1, lat2, lon2) {
    const R = 6371008.8;
    const dLat = ((lat2 - lat1) * Math.PI) / 180;
    const dLon = ((lon2 - lon1) * Math.PI) / 180;
    const a =
      Math.sin(dLat / 2) ** 2 +
      Math.cos((lat1 * Math.PI) / 180) *
        Math.cos((lat2 * Math.PI) / 180) *
        Math.sin(dLon / 2) ** 2;
    return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(Math.max(0, 1 - a)));
  }

  function approxGroupCenter(participants) {
    if (!participants.length) return { lat: 20.5937, lon: 78.9629 };
    const sum = participants.reduce(
      (acc, p) => ({ lat: acc.lat + p.lat, lon: acc.lon + p.lon }),
      { lat: 0, lon: 0 }
    );
    return {
      lat: sum.lat / participants.length,
      lon: sum.lon / participants.length,
    };
  }

  function estimateSearchRadiusMeters(participants, center) {
    if (participants.length <= 1) return 2500;
    let maxKm = 0;
    participants.forEach((p) => {
      const km = approxHaversineMeters(p.lat, p.lon, center.lat, center.lon) / 1000;
      if (km > maxKm) maxKm = km;
    });
    if (maxKm <= 3.0) return 1800;
    if (maxKm <= 10.0) return 3000;
    if (maxKm <= 30.0) return 5000;
    return 8000;
  }

  function samplePathPoint(pts, progress) {
    if (progress <= 0) return pts[0];
    if (progress >= 1) return pts[pts.length - 1];
    const maxIdx = pts.length - 1;
    const exact = progress * maxIdx;
    const idx = Math.floor(exact);
    const frac = exact - idx;
    const a = pts[idx];
    const b = pts[Math.min(idx + 1, maxIdx)];
    return {
      lat: a.lat + (b.lat - a.lat) * frac,
      lng: a.lng + (b.lng - a.lng) * frac,
    };
  }

  function easeInOutSine(t) {
    return 0.5 * (1 - Math.cos(Math.PI * t));
  }

  function stopMapSearchAnimation() {
    searchAnimRunId += 1;
    if (searchAnimRaf) {
      cancelAnimationFrame(searchAnimRaf);
      searchAnimRaf = 0;
    }
    if (gmapSearchOverlays.length) {
      gmapSearchOverlays.forEach((ov) => ov.setMap(null));
      gmapSearchOverlays = [];
    }
    if (leafletLayers?.searching) {
      leafletLayers.searching.clearLayers();
    }
    el.mapSearchScanner?.classList.add("hidden");
  }

  function startMapSearchAnimation() {
    stopMapSearchAnimation();
    if (!state.participants.length) return;

    const runId = ++searchAnimRunId;
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const approxCenter = approxGroupCenter(state.participants);
    const previewRadiusM = estimateSearchRadiusMeters(state.participants, approxCenter);
    const activeVibe = state.vibes.find((v) => v.id === state.vibeId);
    const vibeLabel = activeVibe ? activeVibe.label.toLowerCase() : "spots";

    if (el.mapDiscoverText) {
      el.mapDiscoverText.textContent = `Checking ${vibeLabel} within ~${(previewRadiusM / 1000).toFixed(1)} km for ${
        state.participants.length
      } ${state.participants.length === 1 ? "person" : "people"}`;
    }
    if (!reducedMotion) {
      el.mapSearchScanner?.classList.remove("hidden");
    }
    if (reducedMotion) return;

    const rippleMaxM = Math.min(2600, Math.max(450, previewRadiusM * 0.36));
    const startTime = performance.now();

    if (mapEngine === "google" && gmap) {
      const searchZone = new google.maps.Circle({
        map: gmap,
        center: { lat: approxCenter.lat, lng: approxCenter.lon },
        radius: previewRadiusM,
        strokeColor: "#ff4d2e",
        strokeOpacity: 0.42,
        strokeWeight: 1.5,
        fillColor: "#ff4d2e",
        fillOpacity: 0.05,
        clickable: false,
        zIndex: 30,
      });
      const centerHalo = new google.maps.Circle({
        map: gmap,
        center: { lat: approxCenter.lat, lng: approxCenter.lon },
        radius: Math.max(120, previewRadiusM * 0.09),
        strokeColor: "#ff4d2e",
        strokeOpacity: 0.65,
        strokeWeight: 1.5,
        fillColor: "#ff4d2e",
        fillOpacity: 0.16,
        clickable: false,
        zIndex: 33,
      });
      gmapSearchOverlays.push(searchZone, centerHalo);

      const userTracks = state.participants.map((p, idx) => {
        const color = p.color || "#ff4d2e";
        const pathPts = buildCurvedPath(
          p.lat,
          p.lon,
          approxCenter.lat,
          approxCenter.lon,
          idx % 2 === 0 ? 1 : -1,
          28
        );
        // Subtle curved guide line showing each person's pull toward the middle ground
        const guide = new google.maps.Polyline({
          path: pathPts,
          map: gmap,
          strokeColor: color,
          strokeOpacity: 0.34,
          strokeWeight: 1.75,
          clickable: false,
          zIndex: 31,
        });
        // Single understated hairline ripple around user's pin
        const ripple = new google.maps.Circle({
          map: gmap,
          center: { lat: p.lat, lng: p.lon },
          radius: 80,
          strokeColor: color,
          strokeOpacity: 0.4,
          strokeWeight: 1.25,
          fillColor: color,
          fillOpacity: 0.05,
          clickable: false,
          zIndex: 31,
        });
        // Smooth glowing traveler halo + crisp core bead
        const halo = new google.maps.Marker({
          position: pathPts[0],
          map: gmap,
          clickable: false,
          icon: {
            path: google.maps.SymbolPath.CIRCLE,
            fillColor: color,
            fillOpacity: 0.28,
            strokeWeight: 0,
            scale: 7.5,
          },
          zIndex: 35,
        });
        const bead = new google.maps.Marker({
          position: pathPts[0],
          map: gmap,
          clickable: false,
          icon: {
            path: google.maps.SymbolPath.CIRCLE,
            fillColor: color,
            fillOpacity: 1,
            strokeColor: "#ffffff",
            strokeWeight: 1.8,
            scale: 3.6,
          },
          zIndex: 36,
        });
        gmapSearchOverlays.push(guide, ripple, halo, bead);
        return { ripple, halo, bead, pathPts, phase: (idx * 0.16) % 1 };
      });

      const tickGoogle = (now) => {
        if (runId !== searchAnimRunId) return;
        const tSec = (now - startTime) / 1000;
        const zoneBreath = 0.96 + 0.04 * Math.sin(tSec * 2.4);
        searchZone.setRadius(previewRadiusM * zoneBreath);
        centerHalo.setRadius(Math.max(110, previewRadiusM * (0.08 + 0.025 * Math.sin(tSec * 3.2))));

        userTracks.forEach((tr) => {
          const flowRaw = (tSec * 0.72 + tr.phase) % 1;
          const pt = samplePathPoint(tr.pathPts, easeInOutSine(flowRaw));
          tr.halo.setPosition(pt);
          tr.bead.setPosition(pt);

          const ripRaw = (tSec * 0.65 + tr.phase) % 1;
          const ripEase = 1 - (1 - ripRaw) ** 3;
          tr.ripple.setRadius(70 + ripEase * rippleMaxM);
          tr.ripple.setOptions({
            strokeOpacity: (1 - ripRaw) * 0.36,
            fillOpacity: (1 - ripRaw) * 0.05,
          });
        });

        searchAnimRaf = requestAnimationFrame(tickGoogle);
      };
      searchAnimRaf = requestAnimationFrame(tickGoogle);
      return;
    }

    if (leafletMap && leafletLayers?.searching) {
      const searchZone = L.circle([approxCenter.lat, approxCenter.lon], {
        radius: previewRadiusM,
        color: "#ff4d2e",
        weight: 1.5,
        opacity: 0.45,
        dashArray: "5 5",
        fillColor: "#ff4d2e",
        fillOpacity: 0.05,
      }).addTo(leafletLayers.searching);
      const centerHalo = L.circle([approxCenter.lat, approxCenter.lon], {
        radius: Math.max(120, previewRadiusM * 0.09),
        color: "#ff4d2e",
        weight: 1.5,
        opacity: 0.65,
        fillColor: "#ff4d2e",
        fillOpacity: 0.16,
      }).addTo(leafletLayers.searching);

      const userTracks = state.participants.map((p, idx) => {
        const color = p.color || "#ff4d2e";
        const pathPts = buildCurvedPath(
          p.lat,
          p.lon,
          approxCenter.lat,
          approxCenter.lon,
          idx % 2 === 0 ? 1 : -1,
          28
        );
        L.polyline(
          pathPts.map((pt) => [pt.lat, pt.lng]),
          { color, weight: 1.75, opacity: 0.35 }
        ).addTo(leafletLayers.searching);
        const ripple = L.circle([p.lat, p.lon], {
          radius: 80,
          color,
          weight: 1.25,
          opacity: 0.36,
          fillColor: color,
          fillOpacity: 0.05,
        }).addTo(leafletLayers.searching);
        const halo = L.circleMarker([p.lat, p.lon], {
          radius: 7.5,
          stroke: false,
          fillColor: color,
          fillOpacity: 0.28,
        }).addTo(leafletLayers.searching);
        const bead = L.circleMarker([p.lat, p.lon], {
          radius: 3.6,
          color: "#ffffff",
          weight: 1.8,
          fillColor: color,
          fillOpacity: 1,
        }).addTo(leafletLayers.searching);
        return { ripple, halo, bead, pathPts, phase: (idx * 0.16) % 1 };
      });

      const tickLeaflet = (now) => {
        if (runId !== searchAnimRunId) return;
        const tSec = (now - startTime) / 1000;
        const zoneBreath = 0.96 + 0.04 * Math.sin(tSec * 2.4);
        searchZone.setRadius(previewRadiusM * zoneBreath);
        centerHalo.setRadius(Math.max(110, previewRadiusM * (0.08 + 0.025 * Math.sin(tSec * 3.2))));

        userTracks.forEach((tr) => {
          const flowRaw = (tSec * 0.72 + tr.phase) % 1;
          const pt = samplePathPoint(tr.pathPts, easeInOutSine(flowRaw));
          tr.halo.setLatLng([pt.lat, pt.lng]);
          tr.bead.setLatLng([pt.lat, pt.lng]);

          const ripRaw = (tSec * 0.65 + tr.phase) % 1;
          const ripEase = 1 - (1 - ripRaw) ** 3;
          tr.ripple.setRadius(70 + ripEase * rippleMaxM);
          tr.ripple.setStyle({
            opacity: (1 - ripRaw) * 0.36,
            fillOpacity: (1 - ripRaw) * 0.05,
          });
        });

        searchAnimRaf = requestAnimationFrame(tickLeaflet);
      };
      searchAnimRaf = requestAnimationFrame(tickLeaflet);
    }
  }

  function cancelMapLineAnimation() {
    lineAnimRunId += 1;
    if (lineAnimRaf) {
      cancelAnimationFrame(lineAnimRaf);
      lineAnimRaf = 0;
    }
  }

  function clearMapOverlays() {
    cancelMapLineAnimation();
    if (mapEngine === "google" && gmap) {
      gmapOverlays.forEach((ov) => ov.setMap(null));
      gmapOverlays = [];
      if (gmapInfoWindow) gmapInfoWindow.close();
      return;
    }
    if (leafletLayers) {
      leafletLayers.participants.clearLayers();
      leafletLayers.center.clearLayers();
      leafletLayers.places.clearLayers();
      leafletLayers.spider.clearLayers();
    }
  }

  function buildCurvedPath(fromLat, fromLon, toLat, toLon, curveSign = 1, segments = 26) {
    const dLat = toLat - fromLat;
    const dLon = toLon - fromLon;
    const midLat = (fromLat + toLat) / 2;
    const midLon = (fromLon + toLon) / 2;
    const perpLat = -dLon * 0.11 * curveSign;
    const perpLon = dLat * 0.11 * curveSign;
    const ctrlLat = midLat + perpLat;
    const ctrlLon = midLon + perpLon;

    const pts = [];
    for (let i = 0; i <= segments; i += 1) {
      const t = i / segments;
      const omt = 1 - t;
      pts.push({
        lat: omt * omt * fromLat + 2 * omt * t * ctrlLat + t * t * toLat,
        lng: omt * omt * fromLon + 2 * omt * t * ctrlLon + t * t * toLon,
      });
    }
    return pts;
  }

  function slicePathAtProgress(pts, progress) {
    if (progress <= 0) return [pts[0], pts[0]];
    if (progress >= 1) return pts;
    const maxIdx = pts.length - 1;
    const exact = progress * maxIdx;
    const idx = Math.floor(exact);
    const frac = exact - idx;
    const out = pts.slice(0, idx + 1);
    const a = pts[idx];
    const b = pts[Math.min(idx + 1, maxIdx)];
    out.push({
      lat: a.lat + (b.lat - a.lat) * frac,
      lng: a.lng + (b.lng - a.lng) * frac,
    });
    return out;
  }

  function initLeafletMap() {
    if (leafletMap) return;
    const container = document.getElementById("map");
    container.innerHTML = "";
    leafletMap = L.map("map", { zoomControl: true }).setView([20.5937, 78.9629], 4);
    leafletLayers = {
      participants: L.layerGroup().addTo(leafletMap),
      center: L.layerGroup().addTo(leafletMap),
      searching: L.layerGroup().addTo(leafletMap),
      spider: L.layerGroup().addTo(leafletMap),
      places: L.layerGroup().addTo(leafletMap),
    };
    leafletTileLayer = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      maxZoom: 19,
    }).addTo(leafletMap);
    leafletMap.on("click", (ev) => handleMapClick(ev.latlng.lat, ev.latlng.lng));
    mapEngine = "leaflet";
  }

  function loadGoogleMapsScript(apiKey) {
    return new Promise((resolve, reject) => {
      if (window.google?.maps) {
        resolve();
        return;
      }
      const script = document.createElement("script");
      script.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(apiKey)}`;
      script.async = true;
      script.defer = true;
      script.onload = () => (window.google?.maps ? resolve() : reject(new Error("Maps JS unavailable")));
      script.onerror = () => reject(new Error("Failed to load Google Maps JS"));
      document.head.appendChild(script);
    });
  }

  function applySupportConfig(supportUrl) {
    const clean = typeof supportUrl === "string" ? supportUrl.trim() : "";
    const isValid = /^https?:\/\//i.test(clean);
    const targets = [
      { link: el.supportLink, container: el.supportCard },
      { link: el.topbarSupportLink, container: el.topbarSupportLink },
    ];
    for (const { link, container } of targets) {
      if (!link || !container) continue;
      if (isValid) {
        link.href = clean;
        container.classList.remove("hidden");
      } else {
        link.removeAttribute("href");
        container.classList.add("hidden");
      }
    }
  }

  async function initMapEngine() {
    try {
      const cfg = await api("/api/config");
      applySupportConfig(cfg.support_url);
      if (cfg.map_provider === "google" && cfg.google_maps_api_key) {
        window.gm_authFailure = () => {
          if (mapEngine === "google") {
            gmap = null;
            gmapOverlays = [];
            initLeafletMap();
            renderMapMarkers();
            fitMapToParticipants();
            showToast("Maps JavaScript API not authorized for this key — showing OpenStreetMap.");
          }
        };
        await loadGoogleMapsScript(cfg.google_maps_api_key);
        const container = document.getElementById("map");
        container.innerHTML = "";
        gmap = new google.maps.Map(container, {
          center: { lat: 20.5937, lng: 78.9629 },
          zoom: 4,
          mapTypeControl: false,
          streetViewControl: false,
          fullscreenControl: false,
          styles: state.theme === "dark" ? DARK_GMAP_STYLES : null,
        });
        gmapInfoWindow = new google.maps.InfoWindow();
        gmap.addListener("click", (ev) => handleMapClick(ev.latLng.lat(), ev.latLng.lng()));
        mapEngine = "google";
        return;
      }
    } catch (_) {
      // Fall back to Leaflet/OSM cleanly
    }
    initLeafletMap();
  }

  function applyTheme(theme) {
    state.theme = theme;
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem("lms_theme", theme);
    el.themeToggleBtn.innerHTML = theme === "dark" ? ICONS.sun : ICONS.moon;

    if (mapEngine === "google" && gmap) {
      gmap.setOptions({ styles: theme === "dark" ? DARK_GMAP_STYLES : null });
    }
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function safeUrl(url) {
    if (!url) return "";
    return /^https?:\/\//i.test(url) ? url : "";
  }

  function initials(name) {
    const parts = String(name || "?").trim().split(/\s+/);
    if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
    return String(name || "?").slice(0, 2).toUpperCase();
  }

  let toastTimer = null;
  function showToast(msg) {
    const text =
      typeof msg === "string"
        ? msg
        : msg && typeof msg === "object"
        ? msg.message || msg.msg || JSON.stringify(msg)
        : String(msg ?? "");
    el.toast.textContent = text;
    el.toast.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.toast.classList.add("hidden"), 2800);
  }

  async function api(path, options = {}) {
    const resp = await fetch(path, {
      ...options,
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    });
    if (!resp.ok) {
      let detail = `Request failed (${resp.status})`;
      try {
        const err = await resp.json();
        if (Array.isArray(err?.detail)) {
          detail =
            err.detail
              .map((item) => (typeof item === "string" ? item : item?.msg || JSON.stringify(item)))
              .filter(Boolean)
              .join("; ") || detail;
        } else if (typeof err?.detail === "string" && err.detail.trim()) {
          detail = err.detail;
        } else if (err?.detail && typeof err.detail === "object") {
          detail = err.detail.msg || err.detail.message || JSON.stringify(err.detail);
        }
      } catch (_) {}
      const error = new Error(detail);
      error.status = resp.status;
      throw error;
    }
    return resp.json();
  }

  // Vibes & Preferences
  async function loadVibes() {
    try {
      const data = await api("/api/vibes");
      state.vibes = data.vibes || [];
      if (data.preferences) {
        state.prefCatalog = { ...FALLBACK_PREF_CATALOG, ...data.preferences };
      }
    } catch (_) {
      state.vibes = [
        { id: "talk", label: "Hangout & Talk", tagline: "Cafes, tea & parks" },
        { id: "food", label: "Good Food", tagline: "Restaurants & dining" },
        { id: "date", label: "Date Night", tagline: "Cozy spots & views" },
        { id: "play", label: "Play & Fun", tagline: "Games, bowling & cinema" },
        { id: "pro", label: "Work & Pro Meet", tagline: "Coworking & quiet cafes" },
        { id: "explore", label: "Explore New", tagline: "Museums, sights & markets" },
      ];
      state.prefCatalog = FALLBACK_PREF_CATALOG;
    }
    renderVibes();
    renderPreferences();
  }

  function renderChipRow(container, items, activeSetOrValue, attrName) {
    if (!container) return;
    const isArray = Array.isArray(activeSetOrValue);
    container.innerHTML = (items || [])
      .map((item) => {
        const active = isArray ? activeSetOrValue.includes(item.id) : activeSetOrValue === item.id;
        return `<button type="button" class="chip-btn ${active ? "active" : ""}" data-${attrName}="${escapeHtml(item.id)}">${escapeHtml(item.label)}</button>`;
      })
      .join("");
  }

  function countActivePrefs() {
    const p = state.preferences;
    return (
      (p.budget ? 1 : 0) +
      (p.open_now ? 1 : 0) +
      (p.occasion ? 1 : 0) +
      p.place_types.length +
      p.seating.length +
      p.ambience.length
    );
  }

  function renderPreferences() {
    const p = state.preferences;
    el.budgetGroup?.querySelectorAll("[data-budget]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.budget === (p.budget || ""));
    });
    if (el.openNowToggle) {
      el.openNowToggle.classList.toggle("active", Boolean(p.open_now));
      el.openNowToggle.setAttribute("aria-pressed", p.open_now ? "true" : "false");
    }
    renderChipRow(el.placeTypesGroup, state.prefCatalog.place_types, p.place_types, "place-type");
    renderChipRow(el.seatingGroup, state.prefCatalog.seating, p.seating, "seating");
    renderChipRow(el.ambienceGroup, state.prefCatalog.ambience, p.ambience, "ambience");
    renderChipRow(el.occasionGroup, state.prefCatalog.occasions, p.occasion, "occasion");

    const extraCount =
      p.place_types.length + p.seating.length + p.ambience.length + (p.occasion ? 1 : 0);
    if (el.prefsCountBadge) {
      el.prefsCountBadge.textContent = String(extraCount);
      el.prefsCountBadge.classList.toggle("hidden", extraCount === 0);
    }
    el.clearPrefsBtn?.classList.toggle("hidden", countActivePrefs() === 0);
  }

  async function patchRoomPreferences() {
    if (!state.roomId) return;
    await api(`/api/rooms/${encodeURIComponent(state.roomId)}`, {
      method: "PATCH",
      body: JSON.stringify({ preferences: state.preferences }),
    });
  }

  function renderVibes() {
    el.vibesGrid.innerHTML = state.vibes
      .map((v) => {
        const iconSvg = VIBE_ICONS[v.id] || VIBE_ICONS.explore;
        return `
      <button type="button" class="vibe-card ${v.id === state.vibeId ? "active" : ""}" data-vibe="${escapeHtml(v.id)}">
        <div class="vibe-title">
          <span class="vibe-icon-badge vibe-${escapeHtml(v.id)}">${iconSvg}</span>
          <span>${escapeHtml(v.label)}</span>
        </div>
        <div class="vibe-desc">${escapeHtml(v.tagline)}</div>
      </button>
    `;
      })
      .join("");
  }

  function renderFairnessMode() {
    el.fairnessModeGroup.querySelectorAll(".seg-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.mode === state.fairnessMode);
    });
    if (el.fairnessHint) {
      el.fairnessHint.textContent = FAIRNESS_HINTS[state.fairnessMode] || FAIRNESS_HINTS.balanced;
    }
  }

  function isRoomCreator(roomId) {
    return Boolean(roomId && localStorage.getItem(`lms_room_creator_${roomId}`) === "1");
  }

  function renderRoomBanner() {
    if (!state.roomId) {
      el.roomBanner.classList.add("hidden");
      el.closeRoomBtn?.classList.add("hidden");
      el.shareBtnText.textContent = "Share Group Link";
      return;
    }
    el.roomBanner.classList.remove("hidden");
    el.roomTitleInput.value = state.title;
    el.roomCodeBadge.textContent = `Room #${state.roomId}`;
    el.voterIdentityText.textContent = `Voting as ${state.voterName}`;
    el.shareBtnText.textContent = "Copy Room Link";
    el.closeRoomBtn?.classList.toggle("hidden", !isRoomCreator(state.roomId));
  }

  function generateParticipantId() {
    return `p-${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
  }

  function getSavedUserName() {
    const raw = (localStorage.getItem("lms_user_name") || localStorage.getItem("lms_voter_name") || "").trim();
    return raw && raw !== "Guest" ? raw : "";
  }

  function saveUserName(name) {
    const clean = (name || "").trim().slice(0, 40);
    if (!clean) return "";
    state.voterName = clean;
    localStorage.setItem("lms_user_name", clean);
    localStorage.setItem("lms_voter_name", clean);
    localStorage.setItem("lms_onboarded", "1");
    renderRoomBanner();
    return clean;
  }

  function getSavedUserLocation() {
    try {
      const raw = localStorage.getItem("lms_user_location");
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      if (!Number.isFinite(parsed?.lat) || !Number.isFinite(parsed?.lon)) return null;
      return {
        lat: Number(parsed.lat),
        lon: Number(parsed.lon),
        label: String(parsed.label || "").trim(),
      };
    } catch (_) {
      return null;
    }
  }

  function saveUserLocation({ lat, lon, label }) {
    if (!Number.isFinite(lat) || !Number.isFinite(lon)) return;
    localStorage.setItem(
      "lms_user_location",
      JSON.stringify({
        lat: Number(lat),
        lon: Number(lon),
        label: String(label || "").trim(),
      })
    );
  }

  function persistRoomParticipantId(roomId, pid) {
    if (!roomId || !pid) return;
    state.myParticipantId = pid;
    localStorage.setItem(`lms_room_pid_${roomId}`, pid);
  }

  function getOwnerToken() {
    let tok = localStorage.getItem("lms_owner_token");
    if (!tok) {
      tok =
        typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
          ? crypto.randomUUID()
          : `t-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
      localStorage.setItem("lms_owner_token", tok);
    }
    return tok;
  }

  function canModifyParticipant(p) {
    if (!p) return false;
    if (!state.roomId) return true;
    return Boolean(state.myParticipantId && p.id === state.myParticipantId);
  }

  const COARSE_GPS_ACCURACY_M = 80;

  function detectCurrentLocation({ refineMs = 2500, timeoutMs = 10000 } = {}) {
    return new Promise((resolve, reject) => {
      if (!navigator.geolocation) {
        reject(new Error("Geolocation is not supported by your browser."));
        return;
      }

      let watchId = null;
      let refineTimer = null;
      let overallTimer = null;
      let bestPos = null;
      let settled = false;

      const cleanup = () => {
        if (watchId !== null) {
          navigator.geolocation.clearWatch(watchId);
          watchId = null;
        }
        clearTimeout(refineTimer);
        clearTimeout(overallTimer);
      };

      const finishWithBest = async () => {
        if (settled) return;
        settled = true;
        cleanup();
        if (!bestPos) {
          reject(new Error("Could not access your GPS location."));
          return;
        }
        const { latitude, longitude, accuracy } = bestPos.coords;
        let label = "Current Location";
        try {
          const rev = await api(`/api/reverse?lat=${latitude}&lon=${longitude}`);
          if (rev?.label) label = rev.label;
        } catch (_) {}
        resolve({
          lat: latitude,
          lon: longitude,
          accuracy: Number.isFinite(accuracy) ? Math.round(accuracy) : 0,
          label,
        });
      };

      overallTimer = setTimeout(() => {
        if (bestPos) {
          finishWithBest();
        } else if (!settled) {
          settled = true;
          cleanup();
          reject(new Error("Location request timed out."));
        }
      }, timeoutMs);

      watchId = navigator.geolocation.watchPosition(
        (pos) => {
          if (settled) return;
          const acc = Number.isFinite(pos.coords.accuracy) ? pos.coords.accuracy : Infinity;
          const bestAcc = bestPos && Number.isFinite(bestPos.coords.accuracy) ? bestPos.coords.accuracy : Infinity;
          if (!bestPos || acc < bestAcc) {
            bestPos = pos;
          }
          if (acc <= 35) {
            finishWithBest();
          } else if (!refineTimer) {
            refineTimer = setTimeout(finishWithBest, refineMs);
          }
        },
        (err) => {
          if (settled) return;
          if (bestPos) {
            finishWithBest();
          } else if (err && err.code === 1) {
            settled = true;
            cleanup();
            reject(err);
          }
        },
        { enableHighAccuracy: true, timeout: timeoutMs, maximumAge: 0 }
      );
    });
  }

  async function addParticipant(name, label, lat, lon, options = {}) {
    const cleanName = String(name || "").trim().slice(0, 40) || `Friend ${state.participants.length + 1}`;
    const cleanLabel = String(label || "").trim().slice(0, 100) || `${lat.toFixed(4)}, ${lon.toFixed(4)}`;
    const color = PALETTE[state.participants.length % PALETTE.length];
    const pid = generateParticipantId();

    if (state.roomId) {
      const data = await api(`/api/rooms/${encodeURIComponent(state.roomId)}/participants`, {
        method: "POST",
        body: JSON.stringify({
          id: pid,
          name: cleanName,
          label: cleanLabel,
          lat,
          lon,
          color,
          owner_token: getOwnerToken(),
        }),
      });
      if (options.isSelf) {
        persistRoomParticipantId(state.roomId, pid);
        saveUserLocation({ lat, lon, label: cleanLabel });
      }
      syncRoomState(data.room);
    } else {
      state.participants.push({
        id: pid,
        name: cleanName,
        label: cleanLabel,
        lat,
        lon,
        color,
      });
      if (options.isSelf) {
        state.myParticipantId = pid;
        saveUserLocation({ lat, lon, label: cleanLabel });
      }
      renderParticipants();
      renderMapMarkers();
    }

    el.personNameInput.value = "";
    el.locationSearchInput.value = "";
    el.geocodeDropdown.classList.add("hidden");
    fitMapToParticipants();
    return pid;
  }

  async function updateParticipant(id, patch) {
    const target = state.participants.find((p) => p.id === id);
    if (!target) return;
    if (!canModifyParticipant(target)) {
      showToast("You can only change your own location in a room.");
      return;
    }
    const safePatch = {};
    if (patch.name !== undefined) {
      safePatch.name = String(patch.name || "").trim().slice(0, 40) || target.name;
      target.name = safePatch.name;
    }
    if (patch.label !== undefined) {
      safePatch.label = String(patch.label || "").trim().slice(0, 100);
      target.label = safePatch.label;
    }
    if (patch.lat !== undefined) {
      safePatch.lat = Number(patch.lat);
      target.lat = safePatch.lat;
    }
    if (patch.lon !== undefined) {
      safePatch.lon = Number(patch.lon);
      target.lon = safePatch.lon;
    }

    if (id === state.myParticipantId) {
      if (safePatch.name !== undefined) saveUserName(target.name);
      saveUserLocation({ lat: target.lat, lon: target.lon, label: target.label });
    }

    if (state.roomId) {
      const data = await api(
        `/api/rooms/${encodeURIComponent(state.roomId)}/participants/${encodeURIComponent(id)}`,
        {
          method: "PATCH",
          headers: { "X-Participant-Token": getOwnerToken() },
          body: JSON.stringify(safePatch),
        }
      );
      syncRoomState(data.room);
    } else {
      renderParticipants();
      renderMapMarkers();
    }
    fitMapToParticipants();
  }

  async function removeParticipant(id) {
    const target = state.participants.find((p) => p.id === id);
    if (target && !canModifyParticipant(target)) {
      showToast("You can only remove your own pin in a room.");
      return;
    }
    if (id === state.myParticipantId) {
      if (state.roomId) localStorage.removeItem(`lms_room_pid_${state.roomId}`);
      state.myParticipantId = null;
    }
    if (state.roomId) {
      const data = await api(
        `/api/rooms/${encodeURIComponent(state.roomId)}/participants/${encodeURIComponent(id)}`,
        {
          method: "DELETE",
          headers: { "X-Participant-Token": getOwnerToken() },
        }
      );
      syncRoomState(data.room);
    } else {
      state.participants = state.participants.filter((p) => p.id !== id);
      renderParticipants();
      renderMapMarkers();
    }
  }

  function renderParticipants() {
    const count = state.participants.length;
    el.participantCount.textContent = count >= 2 ? `Ready · ${count} people` : `${count} ${count === 1 ? "person" : "people"}`;
    el.participantCount.classList.toggle("is-ready", count >= 2);
    el.emptyParticipantsMsg.classList.toggle("hidden", count >= 2);
    if (el.mapWelcomeHint) {
      el.mapWelcomeHint.classList.toggle("hidden", count > 0);
    }
    if (el.mobilePlanBadge) {
      el.mobilePlanBadge.textContent = String(count);
      el.mobilePlanBadge.classList.toggle("hidden", count === 0);
    }

    el.participantsList.innerHTML = state.participants
      .map((p) => {
        const editable = canModifyParticipant(p);
        return `
      <li class="participant-item">
        <div class="participant-left">
          <span class="avatar-dot" style="background:${escapeHtml(p.color)}">${escapeHtml(initials(p.name))}</span>
          <div class="participant-info">
            <span class="participant-name-row">
              <span class="participant-name">${escapeHtml(p.name)}</span>
              ${p.id === state.myParticipantId ? `<span class="you-badge">You</span>` : ""}
            </span>
            <span class="participant-loc">${escapeHtml(p.label || `${p.lat.toFixed(3)}, ${p.lon.toFixed(3)}`)}</span>
          </div>
        </div>
        ${
          editable
            ? `<div class="participant-actions">
          <button type="button" class="edit-btn" data-edit-id="${escapeHtml(p.id)}" title="Edit ${escapeHtml(p.name)}'s location" aria-label="Edit ${escapeHtml(p.name)}'s location">${ICONS.edit}</button>
          <button type="button" class="remove-btn" data-remove-id="${escapeHtml(p.id)}" title="Remove ${escapeHtml(p.name)}" aria-label="Remove ${escapeHtml(p.name)}">${ICONS.close}</button>
        </div>`
            : ""
        }
      </li>
    `;
      })
      .join("");
  }

  function fitMapToParticipants() {
    if (state.participants.length === 0) return;

    if (mapEngine === "google" && gmap) {
      if (state.participants.length === 1) {
        const p = state.participants[0];
        gmap.setCenter({ lat: p.lat, lng: p.lon });
        gmap.setZoom(15);
        return;
      }
      const bounds = new google.maps.LatLngBounds();
      state.participants.forEach((p) => bounds.extend({ lat: p.lat, lng: p.lon }));
      if (state.discovery?.center) {
        bounds.extend({ lat: state.discovery.center.lat, lng: state.discovery.center.lon });
      }
      gmap.fitBounds(bounds, 56);
      return;
    }

    if (!leafletMap) return;
    if (state.participants.length === 1) {
      const p = state.participants[0];
      leafletMap.setView([p.lat, p.lon], 15);
      return;
    }
    const bounds = L.latLngBounds(state.participants.map((p) => [p.lat, p.lon]));
    if (state.discovery?.center) {
      bounds.extend([state.discovery.center.lat, state.discovery.center.lon]);
    }
    leafletMap.fitBounds(bounds.pad(0.22));
  }

  function confirmActionModal({ title, text, okLabel = "Confirm", cancelLabel = "Cancel" }) {
    if (!el.dragConfirmModal) return Promise.resolve(true);
    el.dragConfirmTitle.textContent = title;
    el.dragConfirmText.textContent = text;
    if (el.dragConfirmOkBtn) el.dragConfirmOkBtn.textContent = okLabel;
    if (el.dragConfirmCancelBtn) el.dragConfirmCancelBtn.textContent = cancelLabel;
    el.dragConfirmModal.classList.remove("hidden");

    return new Promise((resolve) => {
      const cleanup = (accepted) => {
        el.dragConfirmModal.classList.add("hidden");
        el.dragConfirmOkBtn.removeEventListener("click", onOk);
        el.dragConfirmCancelBtn.removeEventListener("click", onCancel);
        el.dragConfirmModal.removeEventListener("click", onBackdrop);
        document.removeEventListener("keydown", onKey);
        resolve(accepted);
      };
      const onOk = () => cleanup(true);
      const onCancel = () => cleanup(false);
      const onBackdrop = (ev) => {
        if (ev.target === el.dragConfirmModal) cleanup(false);
      };
      const onKey = (ev) => {
        if (ev.key === "Escape") cleanup(false);
      };
      el.dragConfirmOkBtn.addEventListener("click", onOk);
      el.dragConfirmCancelBtn.addEventListener("click", onCancel);
      el.dragConfirmModal.addEventListener("click", onBackdrop);
      document.addEventListener("keydown", onKey);
    });
  }

  function confirmPinMove(name, nextLabel) {
    return confirmActionModal({
      title: `Move ${name}'s location?`,
      text: `Update your pin to "${nextLabel}"? Connected friends will see this change.`,
      okLabel: "Update location",
      cancelLabel: "Keep previous",
    });
  }

  async function onFriendPinDragged(p, lat, lon) {
    if (!canModifyParticipant(p)) {
      renderMapMarkers();
      showToast("You can only change your own location in a room.");
      return;
    }
    const prev = { lat: p.lat, lon: p.lon, label: p.label };
    p.lat = lat;
    p.lon = lon;
    renderMapMarkers();

    let nextLabel = `${lat.toFixed(4)}, ${lon.toFixed(4)}`;
    try {
      const rev = await api(`/api/reverse?lat=${lat}&lon=${lon}`);
      if (rev?.label) nextLabel = rev.label;
    } catch (_) {}

    const needsConfirm = isMobileLayout() || window.matchMedia("(pointer: coarse)").matches;
    if (needsConfirm) {
      const confirmed = await confirmPinMove(p.name, nextLabel);
      if (!confirmed) {
        p.lat = prev.lat;
        p.lon = prev.lon;
        p.label = prev.label;
        renderMapMarkers();
        return;
      }
    }

    try {
      await updateParticipant(p.id, { lat, lon, label: nextLabel });
      showToast(`Updated ${p.name}'s location`);
    } catch (err) {
      p.lat = prev.lat;
      p.lon = prev.lon;
      p.label = prev.label;
      renderMapMarkers();
      showToast(err.message || "Could not save new location.");
    }
  }

  function renderGoogleMarkers(animateLines = false) {
    state.participants.forEach((p) => {
      const draggable = canModifyParticipant(p);
      const marker = new google.maps.Marker({
        position: { lat: p.lat, lng: p.lon },
        map: gmap,
        draggable,
        title: `${p.name} (${p.label || ""})`,
        icon: {
          path: google.maps.SymbolPath.CIRCLE,
          fillColor: p.color || "#3b82f6",
          fillOpacity: 1,
          strokeColor: "#ffffff",
          strokeWeight: 2.5,
          scale: 15,
        },
        label: {
          text: initials(p.name),
          color: "#ffffff",
          fontSize: "11px",
          fontWeight: "800",
        },
        zIndex: 20,
      });
      if (draggable) {
        marker.addListener("dragend", (ev) => {
          onFriendPinDragged(p, ev.latLng.lat(), ev.latLng.lng());
        });
      }
      marker.addListener("click", () => {
        gmapInfoWindow.setContent(`<strong>${escapeHtml(p.name)}</strong><br/>${escapeHtml(p.label || "")}`);
        gmapInfoWindow.open(gmap, marker);
      });
      gmapOverlays.push(marker);
    });

    if (!state.discovery) return;

    const { center, places, search_radius_m } = state.discovery;
    const circle = new google.maps.Circle({
      map: gmap,
      center: { lat: center.lat, lng: center.lon },
      radius: search_radius_m,
      strokeColor: "#f59e0b",
      strokeOpacity: 0.7,
      strokeWeight: 1.5,
      fillColor: "#f59e0b",
      fillOpacity: 0.08,
      clickable: false,
    });
    gmapOverlays.push(circle);

    const centerMarker = new google.maps.Marker({
      position: { lat: center.lat, lng: center.lon },
      map: gmap,
      title: `Fair Center: ${center.label}`,
      icon: {
        path: "M 0,-11 L 3.1,-3.5 L 11,-3.5 L 4.7,1.4 L 7,9 L 0,4.5 L -7,9 L -4.7,1.4 L -11,-3.5 L -3.1,-3.5 Z",
        fillColor: "#ff4d2e",
        fillOpacity: 1,
        strokeColor: "#ffffff",
        strokeWeight: 2,
        scale: 1.3,
      },
      zIndex: 30,
    });
    centerMarker.addListener("click", () => {
      gmapInfoWindow.setContent(
        `<strong>Fair Center</strong><br/>${escapeHtml(center.label)}<br/>Avg ${center.avg_km} km · Max ${center.max_km} km`
      );
      gmapInfoWindow.open(gmap, centerMarker);
    });
    gmapOverlays.push(centerMarker);

    let activeTarget = center;
    places.forEach((place, idx) => {
      const isSelected = place.id === state.selectedPlaceId;
      if (isSelected) activeTarget = place;

      const marker = new google.maps.Marker({
        position: { lat: place.lat, lng: place.lon },
        map: gmap,
        title: `#${idx + 1} ${place.name} (${place.fairness_score}% fair)`,
        icon: {
          path: google.maps.SymbolPath.CIRCLE,
          fillColor: isSelected ? "#ff4d2e" : "#1e293b",
          fillOpacity: 1,
          strokeColor: "#ffffff",
          strokeWeight: 2,
          scale: isSelected ? 15 : 13,
        },
        label: {
          text: String(idx + 1),
          color: "#ffffff",
          fontSize: "11px",
          fontWeight: "800",
        },
        zIndex: isSelected ? 40 : 25,
      });
      marker.addListener("click", () => {
        selectPlace(place.id);
        gmapInfoWindow.setContent(
          `<strong>#${idx + 1} ${escapeHtml(place.name)}</strong><br/>${escapeHtml(place.category)} · ${place.fairness_score}% fair`
        );
        gmapInfoWindow.open(gmap, marker);
      });
      gmapOverlays.push(marker);
    });

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const shouldAnimate = animateLines && !reducedMotion && state.participants.length > 0;
    const runId = ++lineAnimRunId;

    const animItems = state.participants.map((p, idx) => {
      const curveSign = idx % 2 === 0 ? 1 : -1;
      const fullPath = buildCurvedPath(p.lat, p.lon, activeTarget.lat, activeTarget.lon, curveSign);
      const color = p.color || "#6366f1";
      const line = new google.maps.Polyline({
        path: shouldAnimate ? [fullPath[0], fullPath[0]] : fullPath,
        map: gmap,
        strokeColor: color,
        strokeOpacity: shouldAnimate ? 0.9 : 0,
        strokeWeight: shouldAnimate ? 3 : 0,
        icons: shouldAnimate
          ? []
          : [
              {
                icon: { path: "M 0,-1 0,1", strokeOpacity: 0.8, scale: 3 },
                offset: "0",
                repeat: "12px",
              },
            ],
        zIndex: 28,
      });
      gmapOverlays.push(line);

      let tip = null;
      if (shouldAnimate) {
        tip = new google.maps.Marker({
          position: fullPath[0],
          map: gmap,
          clickable: false,
          icon: {
            path: google.maps.SymbolPath.CIRCLE,
            fillColor: color,
            fillOpacity: 1,
            strokeColor: "#ffffff",
            strokeWeight: 2,
            scale: 5.5,
          },
          zIndex: 45,
        });
        gmapOverlays.push(tip);
      }

      return { line, tip, fullPath, color, delay: Math.min(idx * 45, 220) };
    });

    if (shouldAnimate && animItems.length > 0) {
      const durationMs = 820;
      const startTime = performance.now();
      let arrivalTriggered = false;

      const triggerGoogleArrivalPulse = () => {
        if (arrivalTriggered || runId !== lineAnimRunId || !gmap) return;
        arrivalTriggered = true;
        const pulseCircle = new google.maps.Circle({
          map: gmap,
          center: { lat: activeTarget.lat, lng: activeTarget.lon },
          radius: 40,
          strokeColor: "#ff4d2e",
          strokeOpacity: 0.9,
          strokeWeight: 3,
          fillColor: "#ff4d2e",
          fillOpacity: 0.25,
          clickable: false,
          zIndex: 38,
        });
        gmapOverlays.push(pulseCircle);
        const pulseStart = performance.now();
        const pulseStep = (now) => {
          if (runId !== lineAnimRunId) {
            pulseCircle.setMap(null);
            return;
          }
          const p = Math.min(1, (now - pulseStart) / 620);
          const ease = 1 - (1 - p) ** 3;
          pulseCircle.setRadius(40 + ease * 320);
          pulseCircle.setOptions({
            strokeOpacity: (1 - p) * 0.9,
            fillOpacity: (1 - p) * 0.24,
          });
          if (p < 1) {
            requestAnimationFrame(pulseStep);
          } else {
            pulseCircle.setMap(null);
          }
        };
        requestAnimationFrame(pulseStep);
      };

      const step = (now) => {
        if (runId !== lineAnimRunId) return;
        let allDone = true;
        animItems.forEach((item) => {
          const elapsed = Math.max(0, now - startTime - item.delay);
          const raw = Math.min(1, elapsed / durationMs);
          if (raw < 1) allDone = false;
          const eased = 1 - (1 - raw) ** 3;
          const slice = slicePathAtProgress(item.fullPath, eased);
          item.line.setPath(slice);
          if (item.tip) {
            item.tip.setPosition(slice[slice.length - 1]);
          }
        });

        if (!allDone) {
          lineAnimRaf = requestAnimationFrame(step);
        } else {
          lineAnimRaf = 0;
          animItems.forEach((item) => {
            if (item.tip) item.tip.setMap(null);
            item.line.setOptions({
              strokeOpacity: 0,
              icons: [
                {
                  icon: { path: "M 0,-1 0,1", strokeOpacity: 0.8, scale: 3 },
                  offset: "0",
                  repeat: "12px",
                },
              ],
            });
          });
          triggerGoogleArrivalPulse();
        }
      };

      lineAnimRaf = requestAnimationFrame(step);
    }
  }

  function renderMapMarkers(animateLines = false) {
    clearMapOverlays();

    if (mapEngine === "google" && gmap) {
      renderGoogleMarkers(animateLines);
      return;
    }

    if (!leafletMap || !leafletLayers) return;

    state.participants.forEach((p) => {
      const draggable = canModifyParticipant(p);
      const icon = L.divIcon({
        className: "",
        html: `<div class="friend-marker-pin" style="background:${escapeHtml(p.color)}">${escapeHtml(initials(p.name))}</div>`,
        iconSize: [30, 30],
        iconAnchor: [15, 15],
      });
      const marker = L.marker([p.lat, p.lon], { icon, draggable });
      marker.bindTooltip(`<strong>${escapeHtml(p.name)}</strong><br/>${escapeHtml(p.label || "")}`);
      if (draggable) {
        marker.on("dragend", (ev) => {
          const pos = ev.target.getLatLng();
          onFriendPinDragged(p, pos.lat, pos.lng);
        });
      }
      marker.addTo(leafletLayers.participants);
    });

    if (!state.discovery) return;

    const { center, places, search_radius_m } = state.discovery;
    L.circle([center.lat, center.lon], {
      radius: search_radius_m,
      color: "#f59e0b",
      weight: 1.5,
      dashArray: "6 6",
      fillColor: "#f59e0b",
      fillOpacity: 0.08,
    }).addTo(leafletLayers.center);

    const centerIcon = L.divIcon({
      className: "",
      html: `<div class="center-marker-pin" title="Fair Center">${ICONS.star}</div>`,
      iconSize: [34, 34],
      iconAnchor: [17, 17],
    });
    L.marker([center.lat, center.lon], { icon: centerIcon })
      .bindPopup(`<strong>Fair Center</strong><br/>${escapeHtml(center.label)}<br/>Avg ${center.avg_km} km · Max ${center.max_km} km`)
      .addTo(leafletLayers.center);

    let activeTarget = center;
    places.forEach((place, idx) => {
      const isSelected = place.id === state.selectedPlaceId;
      if (isSelected) activeTarget = place;

      const placeIcon = L.divIcon({
        className: "",
        html: `<div class="place-marker-pin ${isSelected ? "selected" : ""}">${idx + 1}</div>`,
        iconSize: [26, 26],
        iconAnchor: [13, 13],
      });
      const marker = L.marker([place.lat, place.lon], { icon: placeIcon });
      marker.bindTooltip(`#${idx + 1} ${escapeHtml(place.name)} (${place.fairness_score}% fair)`);
      marker.on("click", () => selectPlace(place.id));
      marker.addTo(leafletLayers.places);
    });

    // Draw and animate colored lines from every friend to activeTarget (#1 sweet spot)
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const shouldAnimate = animateLines && !reducedMotion && state.participants.length > 0;
    const runId = ++lineAnimRunId;

    const leafletAnimItems = state.participants.map((p, idx) => {
      const curveSign = idx % 2 === 0 ? 1 : -1;
      const fullPath = buildCurvedPath(p.lat, p.lon, activeTarget.lat, activeTarget.lon, curveSign);
      const fullLatLngs = fullPath.map((pt) => [pt.lat, pt.lng]);
      const color = p.color || "#6366f1";
      const line = L.polyline(shouldAnimate ? [fullLatLngs[0], fullLatLngs[0]] : fullLatLngs, {
        color,
        weight: shouldAnimate ? 3 : 2.2,
        opacity: shouldAnimate ? 0.9 : 0.72,
        dashArray: shouldAnimate ? null : "6 6",
      }).addTo(leafletLayers.spider);

      let tip = null;
      if (shouldAnimate) {
        tip = L.circleMarker(fullLatLngs[0], {
          radius: 5,
          color: "#ffffff",
          weight: 2,
          fillColor: color,
          fillOpacity: 1,
        }).addTo(leafletLayers.spider);
      }

      return { line, tip, fullPath, fullLatLngs, delay: Math.min(idx * 45, 220) };
    });

    if (shouldAnimate && leafletAnimItems.length > 0) {
      const durationMs = 820;
      const startTime = performance.now();
      const step = (now) => {
        if (runId !== lineAnimRunId) return;
        let allDone = true;
        leafletAnimItems.forEach((item) => {
          const elapsed = Math.max(0, now - startTime - item.delay);
          const raw = Math.min(1, elapsed / durationMs);
          if (raw < 1) allDone = false;
          const eased = 1 - (1 - raw) ** 3;
          const slice = slicePathAtProgress(item.fullPath, eased).map((pt) => [pt.lat, pt.lng]);
          item.line.setLatLngs(slice);
          if (item.tip) {
            item.tip.setLatLng(slice[slice.length - 1]);
          }
        });

        if (!allDone) {
          lineAnimRaf = requestAnimationFrame(step);
        } else {
          lineAnimRaf = 0;
          leafletAnimItems.forEach((item) => {
            if (item.tip && leafletLayers.spider.hasLayer(item.tip)) {
              leafletLayers.spider.removeLayer(item.tip);
            }
            item.line.setStyle({ weight: 2.2, opacity: 0.72, dashArray: "6 6" });
          });
          const ringMarker = L.marker([activeTarget.lat, activeTarget.lon], {
            interactive: false,
            icon: L.divIcon({
              className: "",
              html: `<div class="sweetspot-arrival-ring"></div>`,
              iconSize: [56, 56],
              iconAnchor: [28, 28],
            }),
          }).addTo(leafletLayers.spider);
          setTimeout(() => {
            if (runId === lineAnimRunId && leafletLayers.spider.hasLayer(ringMarker)) {
              leafletLayers.spider.removeLayer(ringMarker);
            }
          }, 800);
        }
      };
      lineAnimRaf = requestAnimationFrame(step);
    }
  }

  function selectPlace(placeId) {
    state.selectedPlaceId = placeId;
    renderResults();
    renderMapMarkers(true);
    const card = el.placesList.querySelector(`[data-place-id="${CSS.escape(placeId)}"]`);
    if (card) card.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function findSelfCommute(place) {
    const legs = place?.per_person;
    if (!Array.isArray(legs) || legs.length === 0) return null;
    if (state.myParticipantId) {
      const byId = legs.find((pp) => pp.id === state.myParticipantId);
      if (byId) return byId;
    }
    const candidateNames = [state.voterName, getSavedUserName()]
      .map((n) => String(n || "").trim().toLowerCase())
      .filter((n) => n && n !== "guest");
    for (const targetName of candidateNames) {
      const byName = legs.find((pp) => String(pp.name || "").trim().toLowerCase() === targetName);
      if (byName) return byName;
    }
    return null;
  }

  function renderVoteLeaderboard() {
    if (!el.voteLeaderboard || !el.leaderboardList) return;
    const places = state.discovery?.places || [];
    places.forEach((pl) => {
      if (pl?.id && pl?.name) {
        state.placeNameCache[pl.id] = pl.name;
        if (!state.votePlaces[pl.id]) state.votePlaces[pl.id] = pl.name;
      }
    });

    const entries = Object.entries(state.votes || {})
      .filter(([, voters]) => Array.isArray(voters) && voters.length > 0)
      .map(([placeId, voters]) => {
        const discIdx = places.findIndex((p) => p.id === placeId);
        const placeObj = discIdx >= 0 ? places[discIdx] : null;
        const myLeg = placeObj ? findSelfCommute(placeObj) : null;
        return {
          id: placeId,
          name:
            placeObj?.name ||
            state.votePlaces[placeId] ||
            state.placeNameCache[placeId] ||
            `Spot #${placeId.slice(-4)}`,
          voters,
          count: voters.length,
          hasVoted: voters.includes(state.voterName),
          discIdx: discIdx >= 0 ? discIdx : Number.MAX_SAFE_INTEGER,
          canSelect: Boolean(placeObj),
          myLeg,
        };
      })
      .sort((a, b) => b.count - a.count || a.discIdx - b.discIdx);

    if (entries.length === 0) {
      el.voteLeaderboard.classList.add("hidden");
      el.leaderboardList.innerHTML = "";
      return;
    }

    const totalVotes = entries.reduce((sum, item) => sum + item.count, 0);
    if (el.leaderboardTotalBadge) {
      el.leaderboardTotalBadge.textContent = `${totalVotes} ${totalVotes === 1 ? "vote" : "votes"}`;
    }

    el.leaderboardList.innerHTML = entries
      .slice(0, 5)
      .map(
        (item, idx) => {
          const distTitle = item.myLeg ? ` (${item.myLeg.distance_km} km from you, ~${item.myLeg.eta_min} min)` : "";
          return `
      <li class="leaderboard-row ${idx === 0 ? "is-leader" : ""} ${item.id === state.selectedPlaceId ? "selected" : ""}">
        <button
          type="button"
          class="leaderboard-select-btn"
          data-leaderboard-place="${escapeHtml(item.id)}"
          title="${escapeHtml(`${item.name}${distTitle}: ${item.voters.join(", ")}`)}"
        >
          <span class="leaderboard-row-left">
            <span class="leaderboard-rank">${idx + 1}</span>
            <span class="leaderboard-info">
              <span class="leaderboard-name">${escapeHtml(item.name)}</span>
              ${
                item.myLeg
                  ? `<span class="leaderboard-distance"><i class="commute-dot" style="background:${escapeHtml(item.myLeg.color)}"></i><strong>${item.myLeg.distance_km} km</strong> from you · ~${item.myLeg.eta_min}m</span>`
                  : ""
              }
              <span class="leaderboard-voters">${escapeHtml(item.voters.join(", "))}</span>
            </span>
          </span>
        </button>
        <button
          type="button"
          class="leaderboard-count ${item.hasVoted ? "voted" : ""}"
          data-leaderboard-vote="${escapeHtml(item.id)}"
          aria-pressed="${item.hasVoted ? "true" : "false"}"
          title="${escapeHtml(item.hasVoted ? "Remove your vote" : `Vote for ${item.name}`)}"
        >
          ${ICONS.thumb} <span>${item.count}</span>
        </button>
      </li>
    `;
        }
      )
      .join("");

    el.voteLeaderboard.classList.remove("hidden");
  }

  function renderResults() {
    renderVoteLeaderboard();
    if (!state.discovery) return;
    const { center, places, warning, search_radius_m, provider, distance_mode } = state.discovery;
    const providerLabel = provider === "google" ? "Google Places" : "OpenStreetMap";
    const routeLabel = (distance_mode || center.distance_mode) === "route" ? "Driving routes" : "Straight-line est.";

    el.centerSummary.classList.remove("hidden");
    el.centerSummary.innerHTML = `
      <div class="center-summary-head">${ICONS.target}<span>Fair Middle Ground: ${escapeHtml(center.label)}</span></div>
      <span>Avg trip <strong>${center.avg_km} km</strong> · Farthest <strong>${center.max_km} km</strong> · Radius ${(search_radius_m / 1000).toFixed(1)} km · ${escapeHtml(routeLabel)} · ${escapeHtml(providerLabel)}</span>
    `;

    if (warning) {
      el.resultsWarning.textContent = warning;
      el.resultsWarning.classList.remove("hidden");
    } else {
      el.resultsWarning.classList.add("hidden");
    }

    el.placesCountBadge.textContent = `${places.length} spots`;
    el.placesCountBadge.classList.remove("hidden");
    if (el.mobileSpotsBadge) {
      el.mobileSpotsBadge.textContent = String(places.length);
      el.mobileSpotsBadge.classList.toggle("hidden", places.length === 0);
    }

    if (places.length === 0) {
      const radiusKm = (search_radius_m / 1000).toFixed(1);
      const hasFilters = countActivePrefs() > 0 || Boolean(state.customQuery);
      el.placesList.innerHTML = `
        <div class="empty-hint">
          Nothing matching found within <strong>${radiusKm} km</strong> of <strong>${escapeHtml(center.label)}</strong>.
          ${
            hasFilters
              ? `Try clearing a few filters or broadening your search. <button type="button" id="emptyResetFiltersBtn" class="link-btn">Reset filters</button>`
              : `Try switching the agenda vibe or searching a broader keyword.`
          }
        </div>
      `;
      document.getElementById("emptyResetFiltersBtn")?.addEventListener("click", async () => {
        state.preferences = DEFAULT_PREFS();
        state.customQuery = "";
        el.customQueryInput.value = "";
        renderPreferences();
        await patchRoomPreferences();
        await runDiscover();
      });
      return;
    }

    el.placesList.innerHTML = places
      .map((place, idx) => {
        const badgeClass =
          place.fairness_score >= 78
            ? "fairness-high"
            : place.fairness_score >= 55
            ? "fairness-mid"
            : "fairness-low";
        const isSelected = place.id === state.selectedPlaceId;
        const gmapsUrl = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${place.name} ${place.lat},${place.lon}`)}`;
        const siteUrl = safeUrl(place.website);
        const voters = state.votes[place.id] || [];
        const hasVoted = voters.includes(state.voterName);
        const myLeg = findSelfCommute(place);

        return `
        <article class="place-card ${idx === 0 ? "is-top-pick" : ""} ${isSelected ? "selected" : ""}" data-place-id="${escapeHtml(place.id)}">
          <div class="place-top">
            <div>
              <div class="place-title-row">
                <span class="place-rank">${idx + 1}</span>
                <h3 class="place-name">${escapeHtml(place.name)}</h3>
              </div>
              <p class="place-sub">${escapeHtml(place.category)}${place.address ? ` · ${escapeHtml(place.address)}` : ""}</p>
            </div>
            <span class="fairness-badge ${badgeClass}">${place.fairness_score}% Fair</span>
          </div>

          ${
            myLeg
              ? `<div class="my-distance-callout">
                  <span class="my-distance-left">
                    <i class="commute-dot" style="background:${escapeHtml(myLeg.color)}"></i>
                    <span><strong>${myLeg.distance_km} km</strong> from you</span>
                  </span>
                  <span class="my-distance-eta">~${myLeg.eta_min} min${myLeg.distance_source === "route" ? " drive" : ""}</span>
                </div>`
              : ""
          }

          <div class="place-metrics">
            <span>Avg: <strong>${place.avg_km} km</strong></span>
            <span>Max: <strong>${place.max_km} km</strong></span>
            <span>Spread: <strong>${place.spread_km} km</strong></span>
          </div>

          ${
            place.highlights?.length || place.opening_hours
              ? `<div class="tags-row">
                  ${(place.highlights || [])
                    .map((t) => {
                      const raw = String(t);
                      if (raw.startsWith("⭐")) {
                        return `<span class="tag-chip">${ICONS.starSm}${escapeHtml(raw.replace(/^⭐\s*/, ""))}</span>`;
                      }
                      return `<span class="tag-chip">${escapeHtml(raw)}</span>`;
                    })
                    .join("")}
                  ${place.opening_hours ? `<span class="tag-chip">${ICONS.clock} ${escapeHtml(place.opening_hours)}</span>` : ""}
                </div>`
              : ""
          }

          <div class="commute-strip">
            ${place.per_person
              .map((pp) => {
                const isMe = myLeg && pp.id === myLeg.id;
                return `
              <span class="commute-pill ${isMe ? "is-self" : ""}" title="${escapeHtml(pp.name)}: ${pp.distance_km} km (~${pp.eta_min} min)${pp.distance_source === "route" ? " by road" : " straight-line"}">
                <i class="commute-dot" style="background:${escapeHtml(pp.color)}"></i>
                ${escapeHtml(isMe ? `${pp.name} (You)` : pp.name)} <strong>${pp.distance_km} km</strong> (~${pp.eta_min}m)
              </span>
            `;
              })
              .join("")}
          </div>

          <div class="place-actions">
            <div class="place-links">
              <a href="${gmapsUrl}" target="_blank" rel="noopener noreferrer">Google Maps ${ICONS.external}</a>
              ${safeUrl(place.osm_url) ? `<a href="${escapeHtml(place.osm_url)}" target="_blank" rel="noopener noreferrer">${place.source === "google" ? "Place Info" : "OSM"} ${ICONS.external}</a>` : ""}
              ${siteUrl ? `<a href="${escapeHtml(siteUrl)}" target="_blank" rel="noopener noreferrer">Website ${ICONS.external}</a>` : ""}
            </div>
            <button type="button" class="vote-btn ${hasVoted ? "voted" : ""}" data-vote-id="${escapeHtml(place.id)}" title="${escapeHtml(voters.join(", ") || "Vote for this spot")}">
              ${ICONS.thumb} <span>${voters.length}</span>
            </button>
          </div>
        </article>
      `;
      })
      .join("");
  }

  async function runDiscover() {
    if (state.participants.length === 0) {
      showToast("Add at least 1 location (2+ recommended) first!");
      return;
    }

    isDiscoveringLocally = true;
    el.findSpotsBtn.disabled = true;
    el.findSpotsBtn.innerHTML = `<span class="btn-spinner" aria-hidden="true"></span><span>Searching around users...</span>`;
    el.mapDiscoverOverlay?.classList.remove("hidden");
    if (isMobileLayout()) {
      setMobileView("map");
    }
    fitMapToParticipants();
    startMapSearchAnimation();

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const minSearchAnimMs = reducedMotion ? 0 : 850;
    const searchStart = performance.now();

    try {
      const payload = {
        participants: state.participants,
        vibe_id: state.vibeId,
        custom_query: state.customQuery,
        fairness_mode: state.fairnessMode,
        preferences: state.preferences,
        room_id: state.roomId || null,
      };
      const data = await api("/api/discover", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      const elapsed = performance.now() - searchStart;
      if (elapsed < minSearchAnimMs) {
        if (el.mapDiscoverText) {
          const n = data.places?.length || 0;
          el.mapDiscoverText.textContent =
            n > 0
              ? `Found ${n} ${n === 1 ? "spot" : "spots"} near ${data.center.label}`
              : `No spots found near ${data.center.label}`;
        }
        await new Promise((resolve) => setTimeout(resolve, minSearchAnimMs - elapsed));
      }
      stopMapSearchAnimation();
      isDiscoveringLocally = false;
      state.discovery = data;
      state.selectedPlaceId = data.places?.[0]?.id || null;
      renderResults();
      fitMapToParticipants();
      renderMapMarkers(true);
      if (isMobileLayout() && (data.places?.length || 0) > 0) {
        setMobileView("spots");
      }
    } catch (err) {
      stopMapSearchAnimation();
      showToast(err.message || "Could not find places right now.");
    } finally {
      isDiscoveringLocally = false;
      stopMapSearchAnimation();
      el.findSpotsBtn.disabled = false;
      el.findSpotsBtn.innerHTML = `${ICONS.spark}<span>Find Our Meeting Spot</span>`;
      el.mapDiscoverOverlay?.classList.add("hidden");
    }
  }

  let roomPollTimer = null;
  let roomEventSource = null;
  let streamRoomId = null;
  let lastRoomSig = "";
  let isDiscoveringLocally = false;

  function computeRoomSignature(room) {
    return JSON.stringify({
      title: room.title,
      vibe_id: room.vibe_id,
      custom_query: room.custom_query,
      fairness_mode: room.fairness_mode,
      preferences: room.preferences || {},
      discovery: room.discovery || null,
      participants: room.participants || [],
      votes: room.votes || {},
      vote_places: room.vote_places || {},
    });
  }

  function applyRemoteRoomUpdate(room) {
    const sig = computeRoomSignature(room);
    if (sig === lastRoomSig) return;
    const prevParticipantsSig = JSON.stringify(state.participants || []);
    const nextParticipantsSig = JSON.stringify(room.participants || []);
    const participantsChanged = prevParticipantsSig !== nextParticipantsSig;
    const prevDiscoverySig = JSON.stringify(state.discovery || null);
    const nextDiscoverySig = JSON.stringify(room.discovery || null);
    const discoveryChanged = prevDiscoverySig !== nextDiscoverySig;

    syncRoomState(room);
    if (participantsChanged) {
      fitMapToParticipants();
      showToast("Map updated with latest locations");
    } else if (!isDiscoveringLocally && discoveryChanged && state.discovery) {
      fitMapToParticipants();
      renderMapMarkers(true);
      const n = state.discovery.places?.length || 0;
      showToast(
        n > 0
          ? `Showing ${n} searched ${n === 1 ? "spot" : "spots"} for everyone`
          : "Search updated — no spots found"
      );
    }
  }

  function stopRoomStream() {
    if (roomEventSource) {
      roomEventSource.close();
      roomEventSource = null;
    }
    streamRoomId = null;
  }

  function handleRoomClosed(message) {
    const oldRoomId = state.roomId;
    clearInterval(roomPollTimer);
    stopRoomStream();
    if (oldRoomId) {
      localStorage.removeItem(`lms_room_pid_${oldRoomId}`);
      localStorage.removeItem(`lms_room_creator_${oldRoomId}`);
    }
    state.roomId = null;
    state.myParticipantId = null;
    state.participants = [];
    state.votes = {};
    state.votePlaces = {};
    state.discovery = null;
    state.selectedPlaceId = null;
    lastRoomSig = "";
    el.centerSummary?.classList.add("hidden");
    el.resultsWarning?.classList.add("hidden");
    el.placesCountBadge?.classList.add("hidden");
    if (el.placesList) {
      el.placesList.innerHTML = `<p class="empty-hint">Your top hangout picks and each friend's trip time will appear right here.</p>`;
    }
    if (window.location.search.includes("room=")) {
      window.history.replaceState({}, "", window.location.pathname);
    }
    renderRoomBanner();
    renderParticipants();
    renderVoteLeaderboard();
    renderMapMarkers();
    if (message) showToast(message);
  }

  async function refreshRoomNow() {
    if (!state.roomId) return;
    if (document.activeElement === el.roomTitleInput || document.activeElement === el.customQueryInput) return;
    try {
      const data = await api(`/api/rooms/${encodeURIComponent(state.roomId)}`);
      applyRemoteRoomUpdate(data.room);
    } catch (err) {
      if (err?.status === 404) {
        handleRoomClosed("This room was closed or expired after 1 day of inactivity.");
      }
    }
  }

  function startRoomStream() {
    if (!state.roomId) {
      stopRoomStream();
      return;
    }
    if (
      streamRoomId === state.roomId &&
      roomEventSource &&
      roomEventSource.readyState !== EventSource.CLOSED
    ) {
      return;
    }
    stopRoomStream();

    if (typeof EventSource === "undefined") return;
    streamRoomId = state.roomId;
    const es = new EventSource(`/api/rooms/${encodeURIComponent(state.roomId)}/events`);
    roomEventSource = es;
    es.addEventListener("room", (ev) => {
      try {
        const room = JSON.parse(ev.data);
        applyRemoteRoomUpdate(room);
      } catch (_) {}
    });
    es.addEventListener("room_closed", () => {
      handleRoomClosed("This room was closed by the host.");
    });
    es.onerror = () => {
      if (es.readyState === EventSource.CLOSED && roomEventSource === es) {
        roomEventSource = null;
        streamRoomId = null;
      }
    };
  }

  function startRoomPolling() {
    clearInterval(roomPollTimer);
    if (!state.roomId) return;
    startRoomStream();
    roomPollTimer = setInterval(async () => {
      if (!state.roomId || document.visibilityState !== "visible") return;
      if (roomEventSource && roomEventSource.readyState === EventSource.OPEN) return;
      startRoomStream();
      await refreshRoomNow();
    }, 5000);
  }

  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && state.roomId) {
      startRoomStream();
      refreshRoomNow();
    }
  });
  window.addEventListener("focus", () => {
    if (state.roomId) {
      startRoomStream();
      refreshRoomNow();
    }
  });

  window.addEventListener("beforeunload", stopRoomStream);

  function syncRoomState(room) {
    state.roomId = room.id;
    state.title = room.title;
    state.vibeId = room.vibe_id || "talk";
    state.customQuery = room.custom_query || "";
    state.fairnessMode = room.fairness_mode || "balanced";
    state.preferences = { ...DEFAULT_PREFS(), ...(room.preferences || {}) };
    state.participants = room.participants || [];
    state.votes = room.votes || {};
    state.votePlaces = room.vote_places || {};
    if (!isDiscoveringLocally) {
      state.discovery = room.discovery || null;
      const places = state.discovery?.places || [];
      if (!places.some((p) => p.id === state.selectedPlaceId)) {
        state.selectedPlaceId = places[0]?.id || null;
      }
    }

    const storedPid = localStorage.getItem(`lms_room_pid_${room.id}`);
    if (storedPid && state.participants.some((p) => p.id === storedPid)) {
      state.myParticipantId = storedPid;
    } else if (state.myParticipantId && !state.participants.some((p) => p.id === state.myParticipantId)) {
      if (storedPid) localStorage.removeItem(`lms_room_pid_${room.id}`);
      state.myParticipantId = null;
    }

    lastRoomSig = computeRoomSignature(room);
    el.customQueryInput.value = state.customQuery;
    renderRoomBanner();
    renderParticipants();
    renderVibes();
    renderPreferences();
    renderFairnessMode();
    if (state.discovery) {
      renderResults();
    } else {
      renderVoteLeaderboard();
    }
    renderMapMarkers();
    startRoomPolling();
  }

  async function ensureRoomAndCopyLink() {
    if (!state.roomId) {
      const myTok = getOwnerToken();
      const data = await api("/api/rooms", {
        method: "POST",
        headers: { "X-Participant-Token": myTok },
        body: JSON.stringify({
          title: state.title,
          vibe_id: state.vibeId,
          custom_query: state.customQuery,
          fairness_mode: state.fairnessMode,
          preferences: state.preferences,
          discovery: state.discovery,
          owner_token: myTok,
          participants: state.participants.map((p) => ({
            ...p,
            owner_token: p.id === state.myParticipantId ? myTok : "",
          })),
        }),
      });
      localStorage.setItem(`lms_room_creator_${data.room.id}`, "1");
      if (state.myParticipantId) {
        persistRoomParticipantId(data.room.id, state.myParticipantId);
      }
      syncRoomState(data.room);
      const nextUrl = `${window.location.origin}/?room=${encodeURIComponent(data.room.id)}`;
      window.history.replaceState({}, "", nextUrl);
    }

    const shareUrl = `${window.location.origin}/?room=${encodeURIComponent(state.roomId)}`;
    try {
      await navigator.clipboard.writeText(shareUrl);
      showToast("Shareable group link copied!");
    } catch (_) {
      showToast(`Share URL: ${shareUrl}`);
    }
  }

  function isMobileLayout() {
    return window.matchMedia("(max-width: 960px)").matches;
  }

  function setMobileView(view) {
    const next = view === "map" || view === "spots" ? view : "plan";
    state.mobileView = next;
    document.documentElement.setAttribute("data-mobile-view", next);
    el.mobileTabBar?.querySelectorAll("[data-mobile-view]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.mobileView === next);
    });
    if (next === "map") {
      requestAnimationFrame(() => {
        if (mapEngine === "leaflet" && leafletMap) {
          leafletMap.invalidateSize();
        } else if (mapEngine === "google" && gmap && window.google?.maps?.event) {
          google.maps.event.trigger(gmap, "resize");
        }
        fitMapToParticipants();
      });
    } else {
      const scrollBox = document.querySelector(".sidebar-scroll");
      if (scrollBox) scrollBox.scrollTop = 0;
    }
  }

  function setMapPickMode(active, targetLabel = "") {
    state.mapPickActive = active;
    if (!active) {
      state.editingParticipantId = null;
      state.pendingSelfName = null;
    }
    el.toggleMapPickBtn.classList.toggle("active", active);
    el.mapOverlayBanner.classList.toggle("hidden", !active);
    if (active) {
      const actionVerb = state.editingParticipantId ? "move" : "add";
      const displayName =
        targetLabel ||
        state.pendingSelfName ||
        el.personNameInput.value.trim() ||
        `Friend ${state.participants.length + 1}`;
      if (el.mapPickBannerText) {
        el.mapPickBannerText.innerHTML = `Click anywhere on the map to ${actionVerb} <strong>${escapeHtml(displayName)}</strong>`;
      }
      if (isMobileLayout()) {
        setMobileView("map");
      }
    }
    document.getElementById("map").style.cursor = active ? "crosshair" : "";
    if (mapEngine === "google" && gmap) {
      gmap.setOptions({ draggableCursor: active ? "crosshair" : null });
    }
  }

  // Onboarding / Join Room / Edit Location Modal
  const modalState = {
    mode: "first-visit", // "first-visit" | "join-room" | "edit-location"
    participantId: null,
    selectedLoc: null,
    gpsLoading: false,
    userPickedManually: false,
  };
  let prefetchedGpsPromise = null;

  function setModalGeoStatus(kind, text) {
    if (!el.onboardGeoStatus || !el.onboardGeoStatusText) return;
    el.onboardGeoStatus.classList.remove("is-loading", "is-ready", "is-error");
    if (kind) el.onboardGeoStatus.classList.add(kind);
    el.onboardGeoStatusText.textContent = text;
  }

  function showModalError(msg) {
    if (!el.onboardErrorMsg) return;
    if (!msg) {
      el.onboardErrorMsg.textContent = "";
      el.onboardErrorMsg.classList.add("hidden");
      return;
    }
    el.onboardErrorMsg.textContent = msg;
    el.onboardErrorMsg.classList.remove("hidden");
  }

  async function requestModalGps(forceFresh = false) {
    modalState.gpsLoading = true;
    showModalError("");
    setModalGeoStatus("is-loading", "Detecting your current location...");
    try {
      let loc;
      if (!forceFresh && prefetchedGpsPromise) {
        const res = await prefetchedGpsPromise;
        if (!res.ok) throw res.err;
        loc = res.loc;
      } else {
        loc = await detectCurrentLocation();
      }
      modalState.gpsLoading = false;
      if (!modalState.userPickedManually || forceFresh) {
        modalState.selectedLoc = loc;
        modalState.userPickedManually = false;
        const acc = loc.accuracy || 0;
        const accText =
          acc > COARSE_GPS_ACCURACY_M
            ? ` (±${acc}m estimate — search or drag pin if off)`
            : acc > 0
            ? ` (±${acc}m)`
            : "";
        setModalGeoStatus("is-ready", `Selected: ${loc.label}${accText}`);
        if (el.onboardLocationInput && forceFresh) {
          el.onboardLocationInput.value = "";
        }
      }
    } catch (_) {
      modalState.gpsLoading = false;
      if (!modalState.selectedLoc) {
        const savedLoc = getSavedUserLocation();
        if (savedLoc) {
          modalState.selectedLoc = savedLoc;
          setModalGeoStatus("is-ready", `Using saved location: ${savedLoc.label || "Last pin"} (GPS unavailable)`);
        } else {
          setModalGeoStatus("is-error", "Couldn't detect GPS — search your location below or pick on map.");
        }
      }
    }
  }

  function closeOnboardingModal() {
    el.onboardingModal?.classList.add("hidden");
    el.onboardGeocodeDropdown?.classList.add("hidden");
    showModalError("");
  }

  function openOnboardingModal({ mode = "first-visit", participant = null } = {}) {
    if (!el.onboardingModal) return;
    modalState.mode = mode;
    modalState.participantId = participant?.id || null;
    modalState.selectedLoc = null;
    modalState.userPickedManually = false;
    showModalError("");
    if (el.onboardLocationInput) el.onboardLocationInput.value = "";
    el.onboardGeocodeDropdown?.classList.add("hidden");

    if (mode === "edit-location" && participant) {
      el.onboardTitle.textContent = "Update Location";
      el.onboardSubtitle.textContent = `Change ${participant.name}'s location — connected friends see updates immediately.`;
      el.onboardNameInput.value = participant.name || "";
      el.onboardSubmitBtn.textContent = "Save Location";
      el.onboardSkipBtn.textContent = "Cancel";
      modalState.selectedLoc = {
        lat: participant.lat,
        lon: participant.lon,
        label: participant.label || `${participant.lat.toFixed(4)}, ${participant.lon.toFixed(4)}`,
      };
      modalState.userPickedManually = true;
      setModalGeoStatus("is-ready", `Current: ${modalState.selectedLoc.label}`);
    } else if (mode === "join-room") {
      el.onboardTitle.textContent = `Join "${state.title || "Group Meetup"}"`;
      el.onboardSubtitle.textContent = "Enter your name first — your current location is selected by default and editable anytime.";
      el.onboardNameInput.value = getSavedUserName();
      el.onboardSubmitBtn.textContent = "Join Meetup";
      el.onboardSkipBtn.textContent = "Just view map";
      requestModalGps(false);
    } else {
      el.onboardTitle.textContent = "Welcome to MidMeet";
      el.onboardSubtitle.textContent = "Enter your name — we'll select your current location by default so you're ready to go.";
      el.onboardNameInput.value = getSavedUserName();
      el.onboardSubmitBtn.textContent = "Continue";
      el.onboardSkipBtn.textContent = "Skip for now";
      requestModalGps(false);
    }

    el.onboardingModal.classList.remove("hidden");
    setTimeout(() => el.onboardNameInput?.focus(), 40);
  }

  function bindGeocodeAutocomplete(inputEl, dropdownEl, onSelect) {
    if (!inputEl || !dropdownEl) return;
    let timer = null;
    inputEl.addEventListener("input", () => {
      const q = inputEl.value.trim();
      clearTimeout(timer);
      if (q.length < 2) {
        dropdownEl.classList.add("hidden");
        return;
      }
      timer = setTimeout(async () => {
        try {
          const data = await api(`/api/geocode?q=${encodeURIComponent(q)}&limit=5`);
          const rows = data.results || [];
          if (rows.length === 0) {
            dropdownEl.classList.add("hidden");
            return;
          }
          dropdownEl.innerHTML = rows
            .map(
              (r, i) => `
            <button type="button" class="autocomplete-item" data-idx="${i}">
              <strong>${escapeHtml(r.label)}</strong>
              <span>${escapeHtml(r.display_name)}</span>
            </button>
          `
            )
            .join("");
          dropdownEl.classList.remove("hidden");
          dropdownEl.querySelectorAll(".autocomplete-item").forEach((itemBtn) => {
            itemBtn.addEventListener("click", () => {
              const picked = rows[Number(itemBtn.dataset.idx)];
              dropdownEl.classList.add("hidden");
              onSelect(picked);
            });
          });
        } catch (_) {
          dropdownEl.classList.add("hidden");
        }
      }, 320);
    });
  }

  // Event listeners
  el.skipLoaderBtn?.addEventListener("click", dismissCreativeLoader);
  el.replayIntroBtn?.addEventListener("click", () => startCreativeLoader(2200));

  el.themeToggleBtn.addEventListener("click", () => {
    applyTheme(state.theme === "dark" ? "light" : "dark");
  });

  el.shareRoomBtn.addEventListener("click", () => {
    ensureRoomAndCopyLink().catch((e) => showToast(e.message));
  });

  el.changeVoterBtn.addEventListener("click", () => {
    const next = window.prompt("Your name for group voting:", state.voterName);
    if (next && next.trim()) {
      saveUserName(next);
      renderResults();
    }
  });

  el.closeRoomBtn?.addEventListener("click", async () => {
    if (!state.roomId) return;
    const confirmed = await confirmActionModal({
      title: "Close this room?",
      text: "This will end the room for everyone and remove all shared pins and votes.",
      okLabel: "Close room",
      cancelLabel: "Keep open",
    });
    if (!confirmed) return;
    try {
      await api(`/api/rooms/${encodeURIComponent(state.roomId)}`, {
        method: "DELETE",
        headers: { "X-Participant-Token": getOwnerToken() },
      });
      handleRoomClosed("Room closed.");
    } catch (err) {
      showToast(err.message || "Could not close room.");
    }
  });

  el.roomTitleInput.addEventListener("change", async () => {
    state.title = el.roomTitleInput.value.trim() || "Group Meetup";
    if (state.roomId) {
      await api(`/api/rooms/${encodeURIComponent(state.roomId)}`, {
        method: "PATCH",
        body: JSON.stringify({ title: state.title }),
      });
    }
  });

  bindGeocodeAutocomplete(el.locationSearchInput, el.geocodeDropdown, (picked) => {
    addParticipant(el.personNameInput.value, picked.label, picked.lat, picked.lon);
  });

  bindGeocodeAutocomplete(el.onboardLocationInput, el.onboardGeocodeDropdown, (picked) => {
    modalState.userPickedManually = true;
    modalState.selectedLoc = { lat: picked.lat, lon: picked.lon, label: picked.label };
    el.onboardLocationInput.value = picked.label;
    showModalError("");
    setModalGeoStatus("is-ready", `Selected: ${picked.label}`);
  });

  el.onboardRetryGpsBtn?.addEventListener("click", () => {
    requestModalGps(true);
  });

  el.onboardPickOnMapBtn?.addEventListener("click", () => {
    const name = (el.onboardNameInput?.value || "").trim();
    if (modalState.mode !== "edit-location" && !name) {
      showModalError("Please enter your name first.");
      el.onboardNameInput?.focus();
      return;
    }
    if (modalState.mode === "edit-location" && modalState.participantId) {
      const target = state.participants.find((p) => p.id === modalState.participantId);
      const nextName = name || target?.name || "Friend";
      if (target && name && name !== target.name) {
        updateParticipant(target.id, { name: nextName }).catch(() => {});
      }
      closeOnboardingModal();
      state.editingParticipantId = modalState.participantId;
      setMapPickMode(true, nextName);
      return;
    }
    saveUserName(name);
    closeOnboardingModal();
    state.pendingSelfName = name;
    setMapPickMode(true, name);
  });

  el.onboardSkipBtn?.addEventListener("click", () => {
    if (modalState.mode === "first-visit") {
      localStorage.setItem("lms_onboarded", "1");
    }
    closeOnboardingModal();
  });

  el.onboardingForm?.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const name = (el.onboardNameInput?.value || "").trim();
    if (!name) {
      showModalError("Please enter your name.");
      el.onboardNameInput?.focus();
      return;
    }
    if (!modalState.selectedLoc) {
      if (modalState.gpsLoading) {
        showModalError("Still detecting your location — wait a moment, search above, or pick on map.");
      } else {
        showModalError("Please search a location or pick one on the map.");
        el.onboardLocationInput?.focus();
      }
      return;
    }

    el.onboardSubmitBtn.disabled = true;
    try {
      const { lat, lon, label, accuracy } = modalState.selectedLoc;
      if (modalState.mode === "edit-location" && modalState.participantId) {
        await updateParticipant(modalState.participantId, { name, label, lat, lon });
        if (modalState.participantId === state.myParticipantId) {
          saveUserName(name);
        }
        closeOnboardingModal();
        showToast(`Updated ${name}'s location`);
      } else {
        saveUserName(name);
        await addParticipant(name, label, lat, lon, { isSelf: true });
        closeOnboardingModal();
        if (isMobileLayout() && state.roomId) {
          setMobileView("map");
        }
        if (!modalState.userPickedManually && (accuracy || 0) > COARSE_GPS_ACCURACY_M) {
          showToast(`Pinned ${name} (±${accuracy}m estimate) — drag your pin on the map to adjust`);
        } else {
          showToast(state.roomId ? `Welcome ${name}! You're pinned on the map.` : `Pinned ${name} at ${label}`);
        }
      }
    } catch (err) {
      showModalError(err.message || "Could not save location. Please try again.");
    } finally {
      el.onboardSubmitBtn.disabled = false;
    }
  });

  document.addEventListener("click", (ev) => {
    if (!ev.target.closest(".autocomplete-wrap")) {
      el.geocodeDropdown.classList.add("hidden");
      el.onboardGeocodeDropdown?.classList.add("hidden");
    }
  });

  el.useMyLocationBtn.addEventListener("click", async () => {
    el.useMyLocationBtn.disabled = true;
    try {
      const loc = await detectCurrentLocation();
      const targetName = el.personNameInput.value || getSavedUserName() || "Me";
      await addParticipant(targetName, loc.label, loc.lat, loc.lon);
      if ((loc.accuracy || 0) > COARSE_GPS_ACCURACY_M) {
        showToast(`Pinned ${targetName} (±${loc.accuracy}m estimate) — drag pin to adjust`);
      }
    } catch (_) {
      showToast("Could not access your GPS location.");
    } finally {
      el.useMyLocationBtn.disabled = false;
    }
  });

  async function handleMapClick(lat, lon) {
    if (!state.mapPickActive) return;
    const editId = state.editingParticipantId;
    const selfName = state.pendingSelfName;
    setMapPickMode(false);
    let label = `${lat.toFixed(4)}, ${lon.toFixed(4)}`;
    try {
      const rev = await api(`/api/reverse?lat=${lat}&lon=${lon}`);
      if (rev?.label) label = rev.label;
    } catch (_) {}

    if (editId) {
      await updateParticipant(editId, { lat, lon, label });
      showToast("Location updated on map!");
      return;
    }
    if (selfName) {
      await addParticipant(selfName, label, lat, lon, { isSelf: true });
      showToast(`Pinned ${selfName} at ${label}`);
      if (isMobileLayout()) setMobileView(state.roomId ? "map" : "plan");
      return;
    }
    await addParticipant(el.personNameInput.value, label, lat, lon);
    if (isMobileLayout()) setMobileView("plan");
  }

  el.toggleMapPickBtn.addEventListener("click", () => setMapPickMode(!state.mapPickActive));
  el.cancelMapPickBtn.addEventListener("click", () => setMapPickMode(false));

  el.participantsList.addEventListener("click", (ev) => {
    const editBtn = ev.target.closest("[data-edit-id]");
    if (editBtn) {
      const participant = state.participants.find((p) => p.id === editBtn.dataset.editId);
      if (participant) {
        openOnboardingModal({ mode: "edit-location", participant });
      }
      return;
    }
    const removeBtn = ev.target.closest("[data-remove-id]");
    if (removeBtn) removeParticipant(removeBtn.dataset.removeId);
  });

  el.vibesGrid.addEventListener("click", async (ev) => {
    const card = ev.target.closest("[data-vibe]");
    if (!card) return;
    state.vibeId = card.dataset.vibe;
    state.customQuery = "";
    el.customQueryInput.value = "";
    renderVibes();
    if (state.roomId) {
      await api(`/api/rooms/${encodeURIComponent(state.roomId)}`, {
        method: "PATCH",
        body: JSON.stringify({ vibe_id: state.vibeId, custom_query: "" }),
      });
    }
  });

  el.customQueryInput.addEventListener("input", () => {
    state.customQuery = el.customQueryInput.value.trim();
  });

  el.budgetGroup?.addEventListener("click", async (ev) => {
    const btn = ev.target.closest("[data-budget]");
    if (!btn) return;
    state.preferences.budget = btn.dataset.budget;
    renderPreferences();
    await patchRoomPreferences();
  });

  el.openNowToggle?.addEventListener("click", async () => {
    state.preferences.open_now = !state.preferences.open_now;
    renderPreferences();
    await patchRoomPreferences();
  });

  function bindMultiChipGroup(container, key, attrName) {
    container?.addEventListener("click", async (ev) => {
      const btn = ev.target.closest(`[data-${attrName}]`);
      if (!btn) return;
      const val = btn.dataset[attrName.replace(/-([a-z])/g, (_, c) => c.toUpperCase())];
      const list = state.preferences[key];
      const idx = list.indexOf(val);
      if (idx >= 0) {
        list.splice(idx, 1);
      } else {
        list.push(val);
      }
      renderPreferences();
      await patchRoomPreferences();
    });
  }

  bindMultiChipGroup(el.placeTypesGroup, "place_types", "place-type");
  bindMultiChipGroup(el.seatingGroup, "seating", "seating");
  bindMultiChipGroup(el.ambienceGroup, "ambience", "ambience");

  el.occasionGroup?.addEventListener("click", async (ev) => {
    const btn = ev.target.closest("[data-occasion]");
    if (!btn) return;
    const val = btn.dataset.occasion;
    state.preferences.occasion = state.preferences.occasion === val ? "" : val;
    renderPreferences();
    await patchRoomPreferences();
  });

  el.clearPrefsBtn?.addEventListener("click", async () => {
    state.preferences = DEFAULT_PREFS();
    renderPreferences();
    await patchRoomPreferences();
  });

  el.fairnessModeGroup.addEventListener("click", async (ev) => {
    const btn = ev.target.closest("[data-mode]");
    if (!btn) return;
    state.fairnessMode = btn.dataset.mode;
    renderFairnessMode();
    if (state.roomId) {
      await api(`/api/rooms/${encodeURIComponent(state.roomId)}`, {
        method: "PATCH",
        body: JSON.stringify({ fairness_mode: state.fairnessMode }),
      });
    }
  });

  el.findSpotsBtn.addEventListener("click", runDiscover);

  async function togglePlaceVote(placeId) {
    if (!placeId) return;
    if (!state.roomId) {
      await ensureRoomAndCopyLink();
    }
    const placeObj = (state.discovery?.places || []).find((p) => p.id === placeId);
    const placeName = String(
      placeObj?.name || state.votePlaces[placeId] || state.placeNameCache[placeId] || ""
    ).slice(0, 120);

    const data = await api(`/api/rooms/${encodeURIComponent(state.roomId)}/vote`, {
      method: "POST",
      body: JSON.stringify({
        place_id: placeId,
        voter_name: state.voterName,
        place_name: placeName,
      }),
    });
    state.votes = data.votes || {};
    if (data.vote_places) {
      state.votePlaces = data.vote_places;
    } else if (placeName) {
      state.votePlaces[placeId] = placeName;
    }
    renderResults();
    renderVoteLeaderboard();
  }

  el.placesList.addEventListener("click", async (ev) => {
    if (ev.target.closest("a")) return;
    const voteBtn = ev.target.closest("[data-vote-id]");
    if (voteBtn) {
      ev.stopPropagation();
      try {
        await togglePlaceVote(voteBtn.dataset.voteId);
      } catch (err) {
        showToast(err.message || "Could not update vote.");
      }
      return;
    }

    const card = ev.target.closest("[data-place-id]");
    if (card) selectPlace(card.dataset.placeId);
  });

  el.leaderboardList?.addEventListener("click", async (ev) => {
    const voteBtn = ev.target.closest("[data-leaderboard-vote]");
    if (voteBtn) {
      ev.stopPropagation();
      try {
        await togglePlaceVote(voteBtn.dataset.leaderboardVote);
      } catch (err) {
        showToast(err.message || "Could not update vote.");
      }
      return;
    }
    const btn = ev.target.closest("[data-leaderboard-place]");
    if (!btn) return;
    const placeId = btn.dataset.leaderboardPlace;
    const existsInResults = (state.discovery?.places || []).some((p) => p.id === placeId);
    if (existsInResults) {
      selectPlace(placeId);
    } else {
      showToast("Click Find Our Meeting Spot to view this spot on the map.");
    }
  });

  el.mobileTabBar?.addEventListener("click", (ev) => {
    const btn = ev.target.closest("[data-mobile-view]");
    if (btn) setMobileView(btn.dataset.mobileView);
  });

  function scheduleOnboarding(options) {
    if (loaderDismissed) {
      openOnboardingModal(options);
    } else {
      afterLoaderCallback = () => openOnboardingModal(options);
    }
  }

  // Init
  async function init() {
    applyTheme(state.theme);
    setMobileView("plan");
    startCreativeLoader(2350);

    const params = new URLSearchParams(window.location.search);
    const roomId = params.get("room");
    const savedName = getSavedUserName();
    const savedLoc = getSavedUserLocation();
    const isFirstVisit = !localStorage.getItem("lms_onboarded") && !savedName;
    if (roomId || isFirstVisit || (savedName && !savedLoc)) {
      // Begin detecting GPS during splash intro so default location is ready right away
      prefetchedGpsPromise = detectCurrentLocation()
        .then((loc) => ({ ok: true, loc }))
        .catch((err) => ({ ok: false, err }));
    }

    await initMapEngine();
    await loadVibes();
    renderFairnessMode();

    if (roomId) {
      try {
        const data = await api(`/api/rooms/${encodeURIComponent(roomId)}`);
        syncRoomState(data.room);
        fitMapToParticipants();

        const joinedPid = localStorage.getItem(`lms_room_pid_${roomId}`);
        const alreadyInRoom = Boolean(joinedPid && state.participants.some((p) => p.id === joinedPid));
        if (!alreadyInRoom) {
          scheduleOnboarding({ mode: "join-room" });
        } else if (state.participants.length > 0 && !state.discovery) {
          await runDiscover();
        }
        return;
      } catch (err) {
        if (window.location.search.includes("room=")) {
          window.history.replaceState({}, "", window.location.pathname);
        }
        showToast(
          err?.status === 404
            ? "This room was closed or expired — started a fresh session."
            : "Shared room not found — started a fresh session."
        );
      }
    }

    if (savedName) {
      if (savedLoc) {
        await addParticipant(savedName, savedLoc.label, savedLoc.lat, savedLoc.lon, { isSelf: true });
      } else if (prefetchedGpsPromise) {
        const gpsRes = await prefetchedGpsPromise;
        if (gpsRes.ok) {
          await addParticipant(savedName, gpsRes.loc.label, gpsRes.loc.lat, gpsRes.loc.lon, { isSelf: true });
        } else {
          scheduleOnboarding({ mode: "first-visit" });
        }
      }
    } else if (isFirstVisit) {
      scheduleOnboarding({ mode: "first-visit" });
    }
  }

  init();
})();
