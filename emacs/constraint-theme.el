;;; constraint-theme.el --- Contrast-checked theme generator -*- lexical-binding: t; -*-

;; Port of the generator in constraint_theme.py.  Same controls and the
;; same seed give the same palette and the same theme text as the browser
;; tuner; parity_check.py verifies that.

;;; Commentary:

;; Entry point: (constraint-theme-solve CONTROLS) where CONTROLS is an alist
;; with the keys in `constraint-theme-default-controls'.  The result is a
;; plist (:hexes :elisp :report :notes :mode).  `:hexes' is an alist from
;; palette role (a symbol such as `bg-active') to a "#rrggbb" string.

;;; Code:

(require 'cl-lib)
(require 'subr-x)
(require 'constraint-theme-faces)

(defconst constraint-theme-default-controls
  '((accent-hue . 285) (hue-spread . 35) (colorfulness . 45) (depth . 50)
    (chrome . 36) (comment-dimness . 50) (seed . 1) (bg . "#f1f3f4"))
  "Control values the tuner starts with.")

(defconst constraint-theme-bg-presets
  '(("White" . "#ffffff") ("Paper" . "#f6f1e7") ("Ice" . "#e8eef5") ("Mint" . "#e6f2ea")
    ("Black" . "#000000") ("Charcoal" . "#1c1c1c") ("Navy" . "#14213d")
    ("Forest" . "#12261c") ("Plum" . "#2a1a33") ("Teal" . "#0f2b2e"))
  "Named background colors.")

(defconst constraint-theme-sliders
  '((accent-hue "Accent hue" 0 359)
    (hue-spread "Hue spread" 0 100)
    (colorfulness "Colorfulness" 0 100)
    (depth "Depth" 0 100)
    (chrome "Chrome" 0 100)
    (comment-dimness "Comment dimness" 0 100))
  "Slider key, label, minimum and maximum.")

(defconst constraint-theme-control-help
  '((bg . "The exact background color. Light or dark mode, text contrast and every surface color are derived from it.")
    (accent-hue . "Hue of the keyword color, in degrees. Every other syntax hue is placed relative to it.")
    (hue-spread . "How far apart the syntax hue families sit: about 45 degrees of total range at 0 (nearly one family) to about 255 degrees at 100 (a rainbow).")
    (colorfulness . "Overall chroma of the syntax colors, 3 to 13 on average (the highest-chroma role reaches about 18 at 100). Applied to all roles together.")
    (depth . "How far the syntax colors sit from the background in lightness. Low: soft, close to the minimum contrast (4.5:1). High: strong, brighter on dark themes and darker on light ones.")
    (chrome . "How visible the interface surfaces are: the selection, highlighted line and mode-line. Low: flat and nearly neutral. High: clearly stepped from the background and tinted with the keyword color. It does not change the background you picked.")
    (comment-dimness . "How far comments, line numbers and other secondary text fade from the main text. Low: nearly as strong as the text. High: as dim as the 4.5:1 contrast check allows.")
    (seed . "Fixes the small variations (a few degrees of hue, a little lightness and chroma) so the same seed and settings always give the same theme. Randomize picks a new seed and explores nearby settings."))
  "Help text per control.")

;;;; Random numbers
;;
;; Python's `random.Random' is a Mersenne Twister.  Reimplementing it makes a
;; seed mean the same thing here and in the browser tuner.

(defconst constraint-theme--mask32 #xFFFFFFFF)

(defun constraint-theme--mt-init-genrand (mt seed)
  "Fill the 624-word state vector MT from SEED."
  (aset mt 0 (logand seed constraint-theme--mask32))
  (cl-loop for i from 1 below 624
           for prev = (aref mt (1- i))
           do (aset mt i (logand (+ (* 1812433253 (logxor prev (ash prev -30))) i)
                                 constraint-theme--mask32))))

(defun constraint-theme--mt-init-by-array (mt key)
  "Seed MT from the list of 32-bit words KEY, as CPython does."
  (let* ((key (vconcat key))
         (klen (length key))
         (i 1) (j 0))
    (constraint-theme--mt-init-genrand mt 19650218)
    (dotimes (_ (max 624 klen))
      (let ((prev (aref mt (1- i))))
        (aset mt i (logand (+ (logxor (aref mt i) (* (logxor prev (ash prev -30)) 1664525))
                              (aref key j) j)
                           constraint-theme--mask32)))
      (cl-incf i) (cl-incf j)
      (when (>= i 624) (aset mt 0 (aref mt 623)) (setq i 1))
      (when (>= j klen) (setq j 0)))
    (dotimes (_ 623)
      (let ((prev (aref mt (1- i))))
        (aset mt i (logand (- (logxor (aref mt i) (* (logxor prev (ash prev -30)) 1566083941)) i)
                           constraint-theme--mask32)))
      (cl-incf i)
      (when (>= i 624) (aset mt 0 (aref mt 623)) (setq i 1)))
    (aset mt 0 #x80000000)))

(defun constraint-theme-rng (seed)
  "Return a generator for the non-negative integer SEED."
  (let ((mt (make-vector 624 0))
        (key (let ((n (abs seed)) words)
               (if (zerop n) (list 0)
                 (while (> n 0)
                   (push (logand n constraint-theme--mask32) words)
                   (setq n (ash n -32)))
                 (nreverse words)))))
    (constraint-theme--mt-init-by-array mt key)
    (cons mt 624)))

(defun constraint-theme--rng-u32 (rng)
  "Next 32-bit word from RNG."
  (let ((mt (car rng)))
    (when (>= (cdr rng) 624)
      (dotimes (k 624)
        (let* ((y (logior (logand (aref mt k) #x80000000)
                          (logand (aref mt (mod (1+ k) 624)) #x7FFFFFFF)))
               (v (logxor (aref mt (mod (+ k 397) 624)) (ash y -1)
                          (if (zerop (logand y 1)) 0 #x9908B0DF))))
          (aset mt k v)))
      (setcdr rng 0))
    (let ((y (aref mt (cdr rng))))
      (setcdr rng (1+ (cdr rng)))
      (setq y (logxor y (ash y -11)))
      (setq y (logxor y (logand (ash y 7) #x9D2C5680)))
      (setq y (logxor y (logand (ash y 15) #xEFC60000)))
      (logxor y (ash y -18)))))

(defun constraint-theme--rng-random (rng)
  "Float in [0, 1) from RNG."
  (let ((a (ash (constraint-theme--rng-u32 rng) -5))
        (b (ash (constraint-theme--rng-u32 rng) -6)))
    (/ (+ (* a 67108864.0) b) 9007199254740992.0)))

(defun constraint-theme--rng-uniform (rng lo hi)
  "Float between LO and HI from RNG."
  (+ lo (* (- hi lo) (constraint-theme--rng-random rng))))

(defun constraint-theme--bit-length (n)
  "Number of bits needed for the positive integer N."
  (let ((k 0)) (while (> n 0) (setq n (ash n -1) k (1+ k))) k))

(defun constraint-theme--rng-randint (rng lo hi)
  "Integer between LO and HI inclusive from RNG."
  (let* ((n (1+ (- hi lo)))
         (k (constraint-theme--bit-length n))
         (r (ash (constraint-theme--rng-u32 rng) (- k 32))))
    (while (>= r n)
      (setq r (ash (constraint-theme--rng-u32 rng) (- k 32))))
    (+ lo r)))

;;;; Color math

(defconst constraint-theme--xyz-to-lms
  [[0.8189330101 0.3618667424 -0.1288597137]
   [0.0329845436 0.9293118715 0.0361456387]
   [0.0482003018 0.2643662691 0.633851707]])
(defconst constraint-theme--lms-to-xyz
  [[1.2270138511035211 -0.5577999806518222 0.2812561489664678]
   [-0.0405801784232806 1.11225686961683 -0.07167667866560119]
   [-0.0763812845057069 -0.4214819784180126 1.5861632204407947]])
(defconst constraint-theme--lms-to-lab
  [[0.2104542553 0.793617785 -0.0040720468]
   [1.9779984951 -2.428592205 0.4505937099]
   [0.0259040371 0.7827717662 -0.808675766]])
(defconst constraint-theme--lab-to-lms
  [[0.9999999984505196 0.3963377921737678 0.21580375806075877]
   [1.0000000088817607 -0.10556134232365633 -0.0638541747717059]
   [1.0000000546724108 -0.08948418209496577 -1.2914855378640917]])
(defconst constraint-theme--xyz-to-rgb
  [[3.2406 -1.5372 -0.4986] [-0.9689 1.8758 0.0415] [0.0557 -0.204 1.057]])
(defconst constraint-theme--rgb-to-xyz
  [[0.4124 0.3576 0.1805] [0.2126 0.7152 0.0722] [0.0193 0.1192 0.9505]])

(defun constraint-theme--mat (m v)
  "Multiply 3x3 matrix M by the list V."
  (cl-loop for row across m
           collect (+ (* (aref row 0) (nth 0 v)) (* (aref row 1) (nth 1 v))
                      (* (aref row 2) (nth 2 v)))))

(defun constraint-theme--spow (x p)
  "X to the power P, keeping the sign of X."
  (cond ((> x 0) (expt x p)) ((< x 0) (- (expt (- x) p))) (t 0.0)))

(defun constraint-theme--clamp (x lo hi)
  "Limit X to the range LO..HI."
  (max lo (min hi x)))

(defun constraint-theme--wrap-hue (h)
  "H in [0, 360)."
  (mod h 360.0))

(defun constraint-theme--encode (v)
  "sRGB transfer function for linear V."
  (if (<= v 0.0031308) (* v 12.92) (- (* 1.055 (constraint-theme--spow v (/ 1 2.4))) 0.055)))

(defun constraint-theme--decode (v)
  "Inverse sRGB transfer function for V."
  (if (<= v 0.04045) (/ v 12.92) (expt (/ (+ v 0.055) 1.055) 2.4)))

(defun constraint-theme--hex-bytes (hex)
  "The three 0..255 components of HEX."
  (list (string-to-number (substring hex 1 3) 16)
        (string-to-number (substring hex 3 5) 16)
        (string-to-number (substring hex 5 7) 16)))

(defun constraint-theme--oklch-rgb (l c h)
  "Unclamped encoded sRGB list for OKLCH with L and C already divided by 100."
  (let* ((hr (degrees-to-radians h))
         (lab (list l (* c (cos hr)) (* c (sin hr))))
         (lms (mapcar (lambda (x) (* x x x)) (constraint-theme--mat constraint-theme--lab-to-lms lab)))
         (xyz (constraint-theme--mat constraint-theme--lms-to-xyz lms)))
    (mapcar #'constraint-theme--encode (constraint-theme--mat constraint-theme--xyz-to-rgb xyz))))

(defun constraint-theme--to-hex (rgb)
  "Format RGB (floats in 0..1) as a hex string."
  (apply #'format "#%02x%02x%02x"
         (mapcar (lambda (v) (round (* (constraint-theme--clamp v 0.0 1.0) 255))) rgb)))

(defun constraint-theme-oklch-to-hex (l c h)
  "Hex for OKLCH: L 0..100, C 0..~40, H in degrees.\nChroma shrinks until the color fits sRGB."
  (let ((l (/ l 100.0)) (c (/ c 100.0)) (rgb nil) (result nil) (i 0))
    (while (and (not result) (< i 48))
      (setq rgb (constraint-theme--oklch-rgb l c h))
      (if (cl-every (lambda (x) (and (<= 0.0 x) (<= x 1.0))) rgb)
          (setq result (constraint-theme--to-hex rgb))
        (setq c (* c 0.90) i (1+ i))))
    (or result (constraint-theme--to-hex rgb))))

(defun constraint-theme-luminance (hex)
  "WCAG relative luminance of HEX."
  (pcase-let ((`(,r ,g ,b) (mapcar (lambda (x) (constraint-theme--decode (/ x 255.0)))
                                   (constraint-theme--hex-bytes hex))))
    (+ (* 0.2126 r) (* 0.7152 g) (* 0.0722 b))))

(defun constraint-theme-wcag-ratio (a b)
  "WCAG 2 contrast ratio between the hex colors A and B."
  (let ((la (constraint-theme-luminance a)) (lb (constraint-theme-luminance b)))
    (/ (+ (max la lb) 0.05) (+ (min la lb) 0.05))))

(defun constraint-theme--oklab (hex)
  "OKLab (L a b, all times 100) of HEX."
  (let* ((rgb (mapcar (lambda (x) (constraint-theme--decode (/ x 255.0))) (constraint-theme--hex-bytes hex)))
         (xyz (constraint-theme--mat constraint-theme--rgb-to-xyz rgb))
         (lms (mapcar (lambda (x) (constraint-theme--spow x (/ 1 3.0)))
                      (constraint-theme--mat constraint-theme--xyz-to-lms xyz))))
    (mapcar (lambda (x) (* x 100.0)) (constraint-theme--mat constraint-theme--lms-to-lab lms))))

(defun constraint-theme-hex-to-oklch (hex)
  "OKLCH of HEX as a vector [L C H] on the 0..100 scale."
  (pcase-let ((`(,l ,a ,b) (constraint-theme--oklab hex)))
    (vector l (sqrt (+ (* a a) (* b b)))
            (mod (radians-to-degrees (atan b a)) 360.0))))

(defun constraint-theme--delta-e (a b)
  "Distance between the hex colors A and B in OKLab."
  (sqrt (apply #'+ (cl-mapcar (lambda (x y) (let ((d (- x y))) (* d d)))
                              (constraint-theme--oklab a) (constraint-theme--oklab b)))))

(defun constraint-theme--circular-delta (a b)
  "Signed angle from A to B in (-180, 180]."
  (- (mod (+ (- b a) 180) 360.0) 180))

;;;; Contrast plan

(defconst constraint-theme--depth-band-width 26.0
  "Lightness room, beyond the contrast floor, that the Depth control can use.")

(defconst constraint-theme--syntax-roles '(keyword string function type constant number))
(defconst constraint-theme--diagnostic-roles '(error warning success))

(defun constraint-theme--neutral-lightness (bg ratio dark)
  "Lightness of the gray that just reaches RATIO against BG, or nil."
  (let ((far (if dark 100.0 0.0)))
    (cl-flet ((passes (l) (>= (constraint-theme-wcag-ratio (constraint-theme-oklch-to-hex l 0 0) bg) ratio)))
      (when (passes far)
        (let ((fails (aref (constraint-theme-hex-to-oklch bg) 0)) (passing far))
          (dotimes (_ 24)
            (let ((mid (/ (+ fails passing) 2)))
              (if (passes mid) (setq passing mid) (setq fails mid))))
          passing)))))

(defun constraint-theme--plan (bg &optional fg-target)
  "Mode, contrast targets and syntax lightness band for background BG."
  (let* ((fg-target (or fg-target 12.0))
         (white (constraint-theme-wcag-ratio bg "#ffffff"))
         (black (constraint-theme-wcag-ratio bg "#000000"))
         (dark (>= white black))
         (far (if dark 100.0 0.0))
         (best (max white black))
         notes (fg-ratio best) (fg-l far))
    (cl-block found
      (dolist (ratio (cons fg-target (cl-remove-if-not (lambda (r) (< r fg-target)) '(7.0 6.0 4.5 3.0))))
        (let ((l (constraint-theme--neutral-lightness bg ratio dark)))
          (when l (setq fg-ratio ratio fg-l l) (cl-return-from found)))))
    (when (< fg-ratio 7.0)
      (push (format "This background allows at most about %g:1 for body text, below the usual 7:1." fg-ratio) notes))
    (let ((syntax-ratio 3.0) (syntax-l nil))
      (cl-block found
        (dolist (ratio '(4.5 3.0))
          (let* ((l (constraint-theme--neutral-lightness bg ratio dark))
                 (ok (and l (if dark (<= l 84) (>= l 34)))))
            (when ok (setq syntax-ratio ratio syntax-l l) (cl-return-from found)))))
      (cond ((null syntax-l)
             (push "Mid-tone background: only very dark (or very light) syntax colors reach 3:1, so they will look nearly neutral." notes)
             (setq syntax-l (if dark 84.0 34.0)))
            ((< syntax-ratio 4.5)
             (push "Mid-tone background: syntax and diagnostic colors are held to 3:1 instead of 4.5:1." notes)))
      (let ((band (if dark
                      (cons (+ syntax-l 2) (min (+ syntax-l constraint-theme--depth-band-width) 96.0))
                    (cons (max (- syntax-l constraint-theme--depth-band-width) 5.0) (- syntax-l 2)))))
        (list :dark dark :fg-ratio fg-ratio :fg-l fg-l :syntax-ratio syntax-ratio
              :band (cons (min (car band) (cdr band)) (max (car band) (cdr band)))
              :notes (nreverse notes))))))

(defun constraint-theme--checks (plan)
  "Return (SOLVED . DERIVED) lists of (ROLE AGAINST MINIMUM-RATIO)."
  (let ((fg-ratio (min 7.0 (plist-get plan :fg-ratio)))
        (syntax-ratio (plist-get plan :syntax-ratio)))
    (cons (append (list (list 'fg 'bg fg-ratio) (list 'fg 'bg-active (min 4.5 fg-ratio))
                        (list 'modeline-fg 'modeline-bg (min 4.5 fg-ratio)))
                  (mapcar (lambda (r) (list r 'bg syntax-ratio))
                          (append constraint-theme--syntax-roles constraint-theme--diagnostic-roles)))
          (list (list 'fg-muted 'bg (min 4.5 syntax-ratio))
                (list 'fg-subtle 'bg (min 3.0 syntax-ratio))
                (list 'modeline-inactive-fg 'modeline-inactive-bg (min 3.0 syntax-ratio))))))

(defun constraint-theme--hexes (palette bg)
  "Alist of hexes for PALETTE (alist role -> [L C H]), with BG pinned."
  (mapcar (lambda (cell)
            (cons (car cell)
                  (if (eq (car cell) 'bg) bg
                    (let ((v (cdr cell))) (constraint-theme-oklch-to-hex (aref v 0) (aref v 1) (aref v 2))))))
          palette))

(defun constraint-theme--fix-contrast (palette hexes checks dark)
  "Move each check's lightness away from its background until the ratio holds.
PALETTE and HEXES are alists updated in place."
  (let ((step (if dark 1.0 -1.0)))
    (dolist (check checks)
      (pcase-let ((`(,role ,against ,target) check))
        (let ((entry (assq role palette)) (hex-cell (assq role hexes)) (n 0) (done nil))
          (while (and (not done) (< n 100))
            (if (>= (constraint-theme-wcag-ratio (cdr hex-cell) (cdr (assq against hexes))) target)
                (setq done t)
              (let* ((v (cdr entry)) (new-l (constraint-theme--clamp (+ (aref v 0) step) 0 100)))
                (if (= new-l (aref v 0))
                    (setq done t)
                  (aset v 0 new-l)
                  (setcdr hex-cell (constraint-theme-oklch-to-hex new-l (aref v 1) (aref v 2)))
                  (cl-incf n))))))))))

;;;; Layout

(defconst constraint-theme--role-layout
  '((keyword 0.0 0.0 1.3) (function -0.5 5.0 1.15) (type -0.2 -4.0 0.8)
    (string 1.0 2.0 0.95) (constant 0.4 -6.0 0.9) (number 0.4 6.0 0.85))
  "Role, hue offset (fraction of span), lightness offset, relative chroma.")

(defconst constraint-theme--diagnostic-layout
  '((error 25 0.0 15.0) (warning 80 6.0 12.0) (success 145 -4.0 11.0))
  "Role, fixed hue, lightness offset, chroma.")

(defconst constraint-theme--adjacent-pairs
  '((keyword function) (string constant) (type function) (number constant)))
(defconst constraint-theme--min-adjacent-delta-e 6.0)
(defconst constraint-theme--cool-anchor 250)
(defconst constraint-theme--hue-span-per-spread 1.4)
(defconst constraint-theme--fg-contrast-target 10.25)

(defun constraint-theme-control (controls key)
  "Value of KEY in CONTROLS, falling back to the default."
  (cdr (or (assq key controls) (assq key constraint-theme-default-controls))))

(defun constraint-theme-sanitize (controls)
  "Return CONTROLS with every key present and in range."
  (mapcar
   (lambda (default)
     (let* ((key (car default)) (raw (cdr (assq key controls))))
       (cons key
             (cond
              ((eq key 'bg)
               (if (and (stringp raw) (string-match-p "\\`#[0-9a-fA-F]\\{6\\}\\'" raw))
                   (downcase raw) (cdr default)))
              (t (let ((n (if (numberp raw) (truncate raw) (cdr default))))
                   (pcase key
                     ('accent-hue (constraint-theme--clamp n 0 359))
                     ('seed (constraint-theme--clamp n 0 10000000))
                     (_ (constraint-theme--clamp n 0 100)))))))))
   constraint-theme-default-controls))

(defun constraint-theme-randomize (controls)
  "Explore nearby CONTROLS: new seed, small moves in three controls."
  (let* ((c (copy-alist controls))
         (rng (constraint-theme-rng (constraint-theme-control c 'seed))))
    (cl-flet ((set (key v) (setcdr (assq key c) v)))
      (set 'accent-hue (mod (round (+ (constraint-theme-control c 'accent-hue)
                                      (constraint-theme--rng-uniform rng -40 40))) 360))
      (set 'hue-spread (round (constraint-theme--clamp
                               (+ (constraint-theme-control c 'hue-spread)
                                  (constraint-theme--rng-uniform rng -25 25)) 0 100)))
      (set 'depth (round (constraint-theme--clamp
                          (+ (constraint-theme-control c 'depth)
                             (constraint-theme--rng-uniform rng -15 15)) 0 100)))
      (set 'seed (constraint-theme--rng-randint rng 1 10000000)))
    c))

(defun constraint-theme--syntax-layout (controls rng)
  "Alist role -> (H dL C) for each syntax role."
  (let* ((spread (constraint-theme-control controls 'hue-spread))
         (span (+ 30 (* spread constraint-theme--hue-span-per-spread)))
         (base-chroma (+ 3 (* (constraint-theme-control controls 'colorfulness) 0.10)))
         (weights (mapcar (lambda (e) (cons (car e) (nth 3 e)))
                          constraint-theme--role-layout))
         (mean-weight (/ (apply #'+ (mapcar #'cdr weights)) (length weights))))
    (mapcar
     (lambda (e)
       (pcase-let* ((`(,role ,fraction ,d-lightness ,_) e)
                    (hue (+ (constraint-theme-control controls 'accent-hue) (* fraction span)))
                    (h (constraint-theme--wrap-hue (+ hue (constraint-theme--rng-uniform rng -10 10))))
                    (dl (+ d-lightness (constraint-theme--rng-uniform rng -2.5 2.5)))
                    (c (* base-chroma (/ (cdr (assq role weights)) mean-weight)
                          (constraint-theme--rng-uniform rng 0.9 1.1))))
         (list role h dl c)))
     constraint-theme--role-layout)))

(defun constraint-theme--solve-palette (controls)
  "Build the palette; return (PALETTE HEXES PLAN SOLVED DERIVED SIGN)."
  (let* ((bg-hex (constraint-theme-control controls 'bg))
         (bg (constraint-theme-hex-to-oklch bg-hex))
         (plan (constraint-theme--plan bg-hex constraint-theme--fg-contrast-target))
         (dark (plist-get plan :dark))
         (sign (let ((s (if dark 1 -1))) (if (< (plist-get plan :fg-ratio) 9.0) (- s) s)))
         (rng (constraint-theme-rng (constraint-theme-control controls 'seed)))
         (bg-l (aref bg 0)) (bg-c (aref bg 1)) (bg-h (aref bg 2))
         (colored-bg (>= bg-c 1.5))
         (hue-clash (>= bg-c 6))
         (surface-hue (if colored-bg bg-h (- constraint-theme--cool-anchor 15)))
         (chrome-control (constraint-theme-control controls 'chrome))
         (chrome (/ chrome-control 100.0))
         (surface-step (+ 3 (* 0.11 chrome-control)))
         (surface-extra (* 0.05 chrome-control))
         (band-lo (car (plist-get plan :band))) (band-hi (cdr (plist-get plan :band)))
         (depth (constraint-theme-control controls 'depth))
         (depth-offset (if (<= depth 50) (+ 0.5 (* 0.13 depth)) (+ 7.0 (* 0.3 (- depth 50)))))
         (band-mid (if dark (+ band-lo depth-offset) (- band-hi depth-offset)))
         (dimness (constraint-theme-control controls 'comment-dimness))
         (fg-l (constraint-theme--clamp (+ (plist-get plan :fg-l) (if dark 3 -3)) 0 100))
         (neutral-c (if colored-bg (constraint-theme--clamp (* bg-c 0.4) 1.0 3.0) 1.0))
         palette)
    (cl-flet ((off-bg-hue (hue)
                (if (not hue-clash) hue
                  (let ((delta (constraint-theme--circular-delta bg-h hue)))
                    (if (>= (abs delta) 40) hue
                      (constraint-theme--wrap-hue (+ bg-h (if (>= delta 0) 40 -40))))))))
      (let (syntax)
        (dolist (spec (constraint-theme--syntax-layout controls rng))
          (pcase-let ((`(,role ,h ,dl ,c) spec))
            (push (cons role (vector (constraint-theme--clamp (+ band-mid dl) band-lo band-hi)
                                     c (off-bg-hue h)))
                  syntax)))
        (dolist (spec constraint-theme--diagnostic-layout)
          (pcase-let ((`(,role ,hue ,dl ,c) spec))
            (push (cons role (vector (constraint-theme--clamp (+ band-mid dl) band-lo band-hi)
                                     c (off-bg-hue hue)))
                  syntax)))
        (setq syntax (nreverse syntax))
        (let ((chrome-hue (constraint-theme--wrap-hue
                           (+ surface-hue (* (constraint-theme--circular-delta
                                              surface-hue (aref (cdr (assq 'keyword syntax)) 2))
                                             0.6 chrome chrome)))))
          (setq palette
                (append
                 (list (cons 'bg (vector bg-l bg-c bg-h))
                       (cons 'fg (vector fg-l neutral-c surface-hue))
                       (cons 'bg-active (vector (constraint-theme--clamp (+ bg-l (* sign surface-step)) 0 100)
                                                (+ (if colored-bg bg-c 1.5) surface-extra) chrome-hue))
                       (cons 'modeline-bg (vector (constraint-theme--clamp (+ bg-l (/ (* sign surface-step 12) 7.0)) 0 100)
                                                  (+ (if colored-bg (* bg-c 1.1) 2.0) surface-extra) chrome-hue))
                       (cons 'modeline-fg (vector fg-l neutral-c surface-hue)))
                 syntax)))))
    (let* ((checks (constraint-theme--checks plan))
           (hexes (constraint-theme--hexes palette bg-hex)))
      (constraint-theme--fix-contrast palette hexes (car checks) dark)
      (cl-flet ((add (role l c h) (setq palette (append palette (list (cons role (vector l c h)))))))
        (let* ((p (lambda (role) (cdr (assq role palette))))
               (bg-v (funcall p 'bg)) (act (funcall p 'bg-active)) (fg (funcall p 'fg))
               (ml-bg (funcall p 'modeline-bg)) (ml-fg (funcall p 'modeline-fg)))
          (add 'bg-alt (constraint-theme--clamp (+ (aref bg-v 0) (* sign 2.5)) 0 100)
               (constraint-theme--clamp (+ (aref bg-v 1) 1.0) 0 40) surface-hue)
          (add 'bg-hl (/ (+ (aref bg-v 0) (aref act 0)) 2.0) (/ (+ (aref bg-v 1) (aref act 1)) 2.0) (aref act 2))
          (add 'fg-muted (constraint-theme--clamp (+ (aref fg 0) (* (if dark -1 1) (+ 8 (* 0.24 dimness)))) 0 100) (+ neutral-c 1.0) (aref fg 2))
          (add 'fg-subtle (constraint-theme--clamp (+ (aref fg 0) (* (if dark -1 1) (+ 12 (* 0.36 dimness)))) 0 100) (+ neutral-c 0.5) (aref fg 2))
          (add 'modeline-inactive-bg (constraint-theme--clamp (- (aref ml-bg 0) (* sign 5)) 0 100)
               (* (aref ml-bg 1) 0.6) (aref ml-bg 2))
          (add 'modeline-inactive-fg (constraint-theme--clamp (+ (aref ml-fg 0) (if dark -18 18)) 0 100)
               (+ neutral-c 1.0) (aref ml-fg 2))))
      (setq hexes (constraint-theme--hexes palette bg-hex))
      (constraint-theme--fix-contrast palette hexes (cdr checks) dark)
      (list palette hexes plan (car checks) (cdr checks) sign))))

(defconst constraint-theme--hue-names
  '((20 . "red") (55 . "orange") (90 . "amber") (125 . "lime") (150 . "green") (185 . "teal")
    (215 . "cyan") (245 . "azure") (265 . "blue") (290 . "indigo") (315 . "violet") (345 . "magenta")))

(defconst constraint-theme--bg-neutral-chroma 0.5
  "Backgrounds with less OKLCH chroma than this are named by their lightness.")

(defconst constraint-theme--bg-colored-chroma 8.0
  "Backgrounds with at least this OKLCH chroma are named by their hue.
Between the two limits a word for a tinted dark or light background is used.")

(defconst constraint-theme--bg-neutral-words
  '((10 . "black") (40 . "charcoal") (75 . "gray") (97 . "silver") (101 . "white"))
  "Upper lightness bound and word for neutral backgrounds.")

(defconst constraint-theme--bg-dark-words
  '(
    ("red" . "wine")
    ("orange" . "cocoa")
    ("amber" . "olive")
    ("lime" . "moss")
    ("green" . "forest")
    ("teal" . "pine")
    ("cyan" . "lagoon")
    ("azure" . "denim")
    ("blue" . "navy")
    ("indigo" . "midnight")
    ("violet" . "grape")
    ("magenta" . "plum")
    ))

(defconst constraint-theme--bg-light-words
  '(
    ("red" . "rose")
    ("orange" . "peach")
    ("amber" . "cream")
    ("lime" . "sage")
    ("green" . "mint")
    ("teal" . "aqua")
    ("cyan" . "ice")
    ("azure" . "mist")
    ("blue" . "periwinkle")
    ("indigo" . "lavender")
    ("violet" . "lilac")
    ("magenta" . "blush")
    ))

(defun constraint-theme--hue-name (hue)
  "Name of the entry in `constraint-theme--hue-names' nearest to HUE."
  (cdr (cl-reduce (lambda (a b)
                    (if (< (abs (constraint-theme--circular-delta hue (car b)))
                           (abs (constraint-theme--circular-delta hue (car a))))
                        b a))
                  constraint-theme--hue-names)))

(defun constraint-theme--background-word (bg mode)
  "Word for the background BG, a vector [L C H], in MODE."
  (let ((hue (constraint-theme--hue-name (aref bg 2))))
    (cond ((>= (aref bg 1) constraint-theme--bg-colored-chroma) hue)
          ((< (aref bg 1) constraint-theme--bg-neutral-chroma)
           (cdr (cl-find-if (lambda (e) (< (aref bg 0) (car e))) constraint-theme--bg-neutral-words)))
          (t (cdr (assoc hue (if (equal mode "dark")
                                 constraint-theme--bg-dark-words
                               constraint-theme--bg-light-words)))))))

(defun constraint-theme-name (controls mode)
  "Deterministic theme name for CONTROLS in MODE.
An example is `constraint-navy-green-prismatic'.  The parts are a word for
the background, the accent hue name, and the first control far from neutral,
left out when none is."
  (let* ((c (lambda (key) (constraint-theme-control controls key)))
         (bg (constraint-theme-hex-to-oklch (funcall c 'bg)))
         (background (constraint-theme--background-word bg mode))
         (hue (constraint-theme--hue-name (funcall c 'accent-hue)))
         (adjective (cl-loop for (word . hit) in
                                 `(("prismatic" . ,(>= (funcall c 'hue-spread) 70))
                                   ("vivid" . ,(>= (funcall c 'colorfulness) 70))
                                   ("muted" . ,(<= (funcall c 'colorfulness) 20))
                                   ("mono" . ,(<= (funcall c 'hue-spread) 12))
                                   ("deep" . ,(>= (funcall c 'depth) 75))
                                   ("soft" . ,(<= (funcall c 'depth) 25))
                                   ("tinted" . ,(>= (funcall c 'chrome) 70)))
                                 when hit return word)))
    (string-join (append (list "constraint" background hue) (and adjective (list adjective))) "-")))

(defun constraint-theme-solve (controls)
  "Generate the theme for CONTROLS; see the Commentary for the result."
  (pcase-let* ((controls (constraint-theme-sanitize controls))
               (`(,_palette ,hexes ,plan ,solved ,derived ,_sign) (constraint-theme--solve-palette controls))
               (mode (if (plist-get plan :dark) "dark" "light"))
               (name (constraint-theme-name controls mode))
               (notes (copy-sequence (plist-get plan :notes))))
    (dolist (pair constraint-theme--adjacent-pairs)
      (let ((d (constraint-theme--delta-e (cdr (assq (car pair) hexes)) (cdr (assq (cadr pair) hexes)))))
        (when (< d constraint-theme--min-adjacent-delta-e)
          (setq notes (append notes (list (format "%s and %s are hard to tell apart (difference %.1f, want %g or more). Raise Hue spread or Colorfulness."
                                                  (car pair) (cadr pair) d constraint-theme--min-adjacent-delta-e)))))))
    (list :hexes hexes
          :elisp (constraint-theme-render hexes name)
          :report (mapcar (lambda (check)
                            (pcase-let ((`(,role ,against ,target) check))
                              (list :role role :against against :target target
                                    :ratio (constraint-theme-wcag-ratio (cdr (assq role hexes)) (cdr (assq against hexes))))))
                          (append solved derived))
          :notes notes
          :mode mode
          :name name)))

;;;; Theme text

(defconst constraint-theme--let-vars
  '(bg bg-active bg-alt bg-hl fg fg-muted fg-subtle keyword string function type constant number
       error warning success modeline-bg modeline-fg modeline-inactive-bg modeline-inactive-fg))

(defun constraint-theme--var-name (role)
  "Name of ROLE in the generated `let'."
  (if (eq role 'function) 'function-name role))

(defun constraint-theme-render (hexes name)
  "Theme source text for HEXES under the theme NAME."
  (progn
    (concat
     (format ";;; %s-theme.el --- Generated constraint theme -*- lexical-binding: t; -*-\n\n" name)
     (format "(deftheme %s\n  \"Generated Emacs theme with WCAG-checked contrast.\")\n\n" name)
     "(let ((class '((class color) (min-colors 89)))\n      "
     (mapconcat (lambda (role) (format "(%s \"%s\")" (constraint-theme--var-name role) (cdr (assq role hexes))))
                constraint-theme--let-vars "\n      ")
     ")\n  (custom-theme-set-faces\n"
     (format "   '%s\n" name)
     (constraint-theme--render-faces)
     "))\n\n"
     (format "(provide-theme '%s)\n" name)
     (format ";;; %s-theme.el ends here\n" name))))

(defun constraint-theme-face-spec (face hexes)
  "Face attribute plist for FACE with palette colors from HEXES."
  (let ((attrs (cadr (assq face constraint-theme-faces))) spec)
    (while attrs
      (let ((attr (pop attrs)) (v (pop attrs)))
        (push attr spec)
        (push (cond ((symbolp v) (cdr (assq v hexes)))
                    ((equal v "t") t)
                    ((equal v "nil") nil)
                    (t (intern v)))
              spec)))
    (nreverse spec)))

(defun constraint-theme--render-faces ()
  "The face clauses of the theme text."
  (mapconcat
   (lambda (face)
     (let ((parts nil) (attrs (cadr face)))
       (while attrs
         (let ((attr (pop attrs)) (v (pop attrs)))
           (push (format "%s %s" attr
                         (if (symbolp v) (format ",%s" (constraint-theme--var-name v)) v))
                 parts)))
       (format "   `(%s ((,class (%s))))" (car face) (string-join (nreverse parts) " "))))
   constraint-theme-faces "\n"))

(provide 'constraint-theme)
;;; constraint-theme.el ends here
