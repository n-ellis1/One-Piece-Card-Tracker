// Live card thumbnails (LC-07): when one fails to load, remove it and show the
// placeholder and the View on TCGplayer link that the page already holds.
// Loaded in <head>, so the capturing listener is ready before any image errors.
(function () {
  "use strict";

  function showFallback(image) {
    // A card summary or a Wanted poster: the element holding this card's fallback.
    var scope = image.closest("[data-thumbnail-scope]");
    if (!scope) {
      return;
    }
    scope.querySelectorAll(".thumbnail-fallback").forEach(function (element) {
      element.hidden = false;
    });
    image.remove();
  }

  // Image errors don't bubble, so listen in the capture phase.
  document.addEventListener(
    "error",
    function (event) {
      var target = event.target;
      if (target instanceof HTMLImageElement && target.hasAttribute("data-live-thumbnail")) {
        showFallback(target);
      }
    },
    true
  );

  // Catch any image that failed before the listener could see it.
  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("img[data-live-thumbnail]").forEach(function (image) {
      if (image.complete && image.naturalWidth === 0) {
        showFallback(image);
      }
    });
  });
})();
