;;; constraint-tuner.el --- Theme tuner inside Emacs, built on vui.el -*- lexical-binding: t; -*-

;; Emacs front end for the same generator the browser tuner
;; (constraint_theme.py) uses.  Same controls and seed give the same
;; theme.  M-x constraint-tuner opens a controls buffer and a preview buffer
;; side by side; the preview shows real faces in real buffer text.

;;; Commentary:

;; Controls: click a slider bar to set it, or use the - and + buttons.  With
;; point on a bar, <left>/<right> change it by 1 and S-<left>/S-<right> by 10.
;; "Apply to Emacs" loads the theme globally; "Revert Emacs theme" restores
;; the themes that were active before the first apply, from either tuner.

;;; Code:

(require 'cl-lib)
(require 'subr-x)
(require 'vui)
(require 'constraint-theme)

(defgroup constraint-tuner nil
  "Interactive theme tuner."
  :group 'faces
  :prefix "constraint-tuner-")

(defcustom constraint-tuner-output-directory nil
  "Directory proposed for saved theme files; nil means the library's directory."
  :type '(choice (const nil) directory))

(defconst constraint-tuner-buffer-name "*Constraint Tuner*")
(defconst constraint-tuner-preview-buffer-name "*Constraint Preview*")
(defconst constraint-tuner--history-limit 20)
(defconst constraint-tuner--bar-width 24)
(defconst constraint-tuner--preview-width 66)
(defconst constraint-tuner--library-directory
  (file-name-directory (or load-file-name buffer-file-name default-directory)))

;;;; Preview buffer

(defun constraint-tuner--spec (hexes face)
  "Face spec for FACE with the palette HEXES."
  (constraint-theme-face-spec face hexes))

(defun constraint-tuner--line (hexes segments &optional base)
  "Propertized line for SEGMENTS, padded to the preview width.
A segment is a string (drawn with BASE, default `default') or (FACE . TEXT)."
  (let* ((default (constraint-tuner--spec hexes (or base 'default)))
         (plain (constraint-tuner--spec hexes 'default))
         (text (mapconcat
                (lambda (seg)
                  (if (stringp seg)
                      (propertize seg 'face default)
                    (propertize (cdr seg) 'face
                                (list (constraint-tuner--spec hexes (car seg)) default plain))))
                segments ""))
         (pad (max 0 (- constraint-tuner--preview-width (string-width text)))))
    (concat text (propertize (make-string pad ?\s) 'face default) "\n")))

(defun constraint-tuner--gutter (n current)
  "Line number cell for line N; CURRENT marks the line with point."
  (cons (if current 'line-number-current-line 'line-number)
        (format " %2d " n)))

(defun constraint-tuner--code-lines ()
  "Segments of the Python sample."
  `(((font-lock-comment-face . "# constraint-solved preview buffer"))
    ((font-lock-keyword-face . "def") " " (font-lock-function-name-face . "score_theme")
     "(" (font-lock-constant-face . "palette") "):")
    ("    " (font-lock-keyword-face . "if") " palette[" (font-lock-string-face . "\"keyword\"")
     "] == " (font-lock-string-face . "\"flat\"") ":")
    ("        " (font-lock-keyword-face . "return") " " (font-lock-warning-face . "False"))
    ()
    ("    accent = " (font-lock-number-face . "0.82"))
    ("    token_kind: " (font-lock-type-face . "TokenClass") " = " (font-lock-constant-face . "PRIMARY"))
    ("    " (font-lock-keyword-face . "return") " " (font-lock-function-name-face . "contrast_proxy")
     "(palette, accent)")
    ()
    ((font-lock-comment-face . "# diagnostics"))
    ((success . "ok:") " keyword emphasis improved")
    ((warning . "warn:") " active region may be too saturated")
    ((error . "error:") " monochrome syntax detected")))

(defun constraint-tuner--org-lines ()
  "Segments of the org-mode sample."
  '(((org-document-title . "#+TITLE: Release notes"))
    ((org-meta-line . "#+STARTUP: overview"))
    ((org-level-1 . "* ") (org-todo . "TODO") " " (org-level-1 . "Ship the tuner") " " (org-tag . ":work:"))
    ("  " (org-special-keyword . "SCHEDULED:") " " (org-date . "<2026-12-14 Mon>"))
    ((org-level-2 . "** ") (org-done . "DONE") " " (org-headline-done . "Add dark mode"))
    ((org-level-3 . "*** Contrast checks") " " (org-checkbox . "[2/3]"))
    ((org-level-4 . "**** Notes"))
    ("  - " (org-checkbox . "[X]") " see " (org-link . "[[https://example.com][link]]") ", "
     (org-code . "~code~") ", " (org-verbatim . "=verbatim="))
    ((org-block-begin-line . "#+begin_src python"))
    ((org-block . "print(\"hi\")"))
    ((org-block-end-line . "#+end_src"))
    ("| " (org-table . "name") " | " (org-table . "value") " |")))

(defun constraint-tuner--magit-lines ()
  "Segments of the magit sample."
  '(((magit-section-heading . "Head:") "     " (magit-branch-local . "main") " Fix contrast")
    ((magit-section-heading . "Merge:") "    " (magit-branch-remote . "origin/main") " Fix contrast")
    ((magit-section-heading . "Unstaged changes (1)"))
    ((magit-diff-file-heading . "modified   constraint-theme.el"))
    ((magit-diff-hunk-heading . "@@ -270,6 +270,9 @@ defun constraint-theme-solve"))
    ((magit-diff-context . " context line"))
    ((magit-diff-added . "+added line"))
    ((magit-diff-removed . "-removed line"))
    ((magit-section-heading . "Recent commits"))
    ((magit-hash . "3fa9c21") " " (magit-branch-local . "main") " Two-stage solver "
     (magit-log-author . "dev") " " (magit-log-date . "2 hours ago"))))

(defun constraint-tuner--render-preview (hexes mode)
  "Fill the preview buffer with the sample text for HEXES in MODE."
  (let ((buffer (get-buffer-create constraint-tuner-preview-buffer-name))
        (default (constraint-theme-face-spec 'default hexes)))
    (with-current-buffer buffer
      (let ((inhibit-read-only t) (point (point)))
        (unless (derived-mode-p 'special-mode) (special-mode))
        (local-set-key (kbd "q") #'constraint-tuner-quit)
        (setq-local cursor-type nil truncate-lines t)
        (setq header-line-format nil)
        (kill-local-variable 'face-remapping-alist)
        (face-remap-add-relative 'default :background (plist-get default :background)
                                 :foreground (plist-get default :foreground))
        (erase-buffer)
        (cl-flet ((title (text)
                    (insert (constraint-tuner--line hexes (list (cons 'header-line text)) 'header-line)))
                  (block (title-text lines &optional gutter)
                    (insert (constraint-tuner--line hexes (list (cons 'header-line title-text)) 'header-line))
                    (let ((n 0))
                      (dolist (segments lines)
                        (cl-incf n)
                        (insert (constraint-tuner--line
                                 hexes
                                 (append (and gutter (list (constraint-tuner--gutter n (= n 3)))) segments)
                                 (and gutter (= n 3) 'hl-line)))))
                    (insert "\n")))
          (insert (constraint-tuner--line hexes '("")))
          (block (format " theme-preview.py — %s " mode) (constraint-tuner--code-lines) t)
          (insert (constraint-tuner--line
                   hexes (list (cons 'mode-line " U:---  constraint-theme    Python    L3    Preview ready "))
                   'mode-line))
          (insert (constraint-tuner--line
                   hexes (list (cons 'mode-line-inactive " U:---  other-window    Fundamental    L1 "))
                   'mode-line-inactive))
          (insert (constraint-tuner--line
                   hexes '((isearch . " isearch ") " " (lazy-highlight . " lazy-highlight ") " "
                           (region . " region ") " " (link . "link") " " (shadow . "shadow text")
                           " " (match . " match "))))
          (insert (constraint-tuner--line
                   hexes '((minibuffer-prompt . "M-x ") "load-theme RET")))
          (insert "\n")
          (block " notes.org — org-mode " (constraint-tuner--org-lines))
          (block " magit: project " (constraint-tuner--magit-lines)))
        (goto-char (min point (point-max)))))
    buffer))

(defun constraint-tuner--show-preview (hexes mode)
  "Update the preview buffer and make sure a window shows it."
  (let ((buffer (constraint-tuner--render-preview hexes mode)))
    (unless (or noninteractive (get-buffer-window buffer 'visible))
      (display-buffer buffer '((display-buffer-in-side-window) (side . right) (window-width . 0.5))))
    buffer))

;;;; Emacs apply and revert (shared with the browser tuner's protocol)

(defun constraint-tuner--live-directory ()
  "Directory both tuners write the applied theme to."
  (file-name-as-directory (expand-file-name "constraint-theme-live" temporary-file-directory)))

(defun constraint-tuner--refresh-agent-shell ()
  "Rebuild agent-shell headers after a theme change.
agent-shell bakes face colors into a cached SVG header and does not notice a
new theme, so its banner keeps the old colors until the cache is cleared."
  (when (fboundp 'agent-shell--update-header-and-mode-line)
    (dolist (buffer (buffer-list))
      (with-current-buffer buffer
        (when (and (derived-mode-p 'agent-shell-mode) (boundp 'agent-shell--header-cache))
          (setq agent-shell--header-cache nil)
          (ignore-errors (agent-shell--update-header-and-mode-line)))))))

(defun constraint-tuner-apply (theme text)
  "Load the theme TEXT named THEME into this Emacs and return its name."
  (let* ((name (intern theme))
         (dir (constraint-tuner--live-directory))
         (file (expand-file-name (format "%s-theme.el" name) dir)))
    (make-directory dir t)
    (with-temp-file file (insert text))
    (setq custom-theme-load-path (cons dir (delete dir custom-theme-load-path)))
    (unless (get 'constraint-tuner 'saved)
      (put 'constraint-tuner 'previous
           (seq-remove (lambda (th) (string-prefix-p "constraint-" (symbol-name th)))
                       custom-enabled-themes))
      (put 'constraint-tuner 'saved t))
    (mapc #'disable-theme (copy-sequence custom-enabled-themes))
    (load-theme name t)
    (constraint-tuner--refresh-agent-shell)
    name))

(defun constraint-tuner-revert ()
  "Restore the themes active before the first apply.\nReturn nil when nothing was applied."
  (when (get 'constraint-tuner 'saved)
    (mapc #'disable-theme (copy-sequence custom-enabled-themes))
    (mapc (lambda (th) (load-theme th t)) (reverse (get 'constraint-tuner 'previous)))
    (put 'constraint-tuner 'saved nil)
    (constraint-tuner--refresh-agent-shell)
    t))

;;;; Controls

(defun constraint-tuner--with (controls key value)
  "Copy of CONTROLS with KEY set to VALUE, sanitized."
  (constraint-theme-sanitize
   (cons (cons key value) (assq-delete-all key (copy-alist controls)))))

(defun constraint-tuner--hue-color (hue)
  "A mid-lightness color for HUE, for the accent slider track."
  (constraint-theme-oklch-to-hex 72 14 hue))

(defun constraint-tuner--ink (hex)
  "Black or white text color, whichever reads better on HEX."
  (if (>= (constraint-theme-wcag-ratio hex "#000000") (constraint-theme-wcag-ratio hex "#ffffff"))
      "#000000" "#ffffff"))

(defun constraint-tuner--bar (key min max value hexes on-set)
  "Clickable bar text for control KEY at VALUE; ON-SET receives a new value."
  (let* ((width constraint-tuner--bar-width)
         (filled (round (* width (/ (float (- value min)) (- max min)))))
         (fill-face (list :foreground (cdr (assq 'keyword hexes))))
         (map (make-sparse-keymap))
         (hue-bar (eq key 'accent-hue)))
    (cl-flet ((click (event)
                (interactive "e")
                (let* ((pos (posn-point (event-start event)))
                       (v (and pos (get-text-property pos 'constraint-value))))
                  (when v (funcall on-set v))))
              (step (delta) (lambda () (interactive)
                              (let ((v (get-text-property (point) 'constraint-current)))
                                (funcall on-set (+ (or v value) delta))))))
      (define-key map [mouse-1] #'click)
      (define-key map [down-mouse-1] #'ignore)
      (define-key map (kbd "<left>") (step -1))
      (define-key map (kbd "<right>") (step 1))
      (define-key map (kbd "S-<left>") (step -10))
      (define-key map (kbd "S-<right>") (step 10)))
    (let ((cells
           (cl-loop for i from 0 below width
                    for cell-value = (round (+ min (* (/ (+ i 0.5) width) (- max min))))
                    concat
                    (propertize
                     (cond (hue-bar (if (= i (min (1- width) filled)) "●" "▇"))
                           ((< i filled) "█")
                           (t "░"))
                     'face (cond (hue-bar (list :foreground (constraint-tuner--hue-color
                                                             (* 360.0 (/ (+ i 0.5) width)))))
                                 ((< i filled) fill-face)
                                 (t 'shadow))
                     'constraint-value cell-value
                     'constraint-current value
                     'mouse-face 'highlight))))
      (propertize cells 'keymap map 'help-echo (cdr (assq key constraint-theme-control-help))))))

(defun constraint-tuner--slider-row (spec controls hexes set)
  "One slider row for SPEC = (KEY LABEL MIN MAX); SET is called with (KEY VALUE)."
  (pcase-let* ((`(,key ,label ,min ,max) spec)
               (value (constraint-theme-control controls key))
               (help (cdr (assq key constraint-theme-control-help)))
               (apply-set (lambda (v) (funcall set key (constraint-theme--clamp (round v) min max)))))
    (vui-hstack
     :spacing 0
     (vui-text (format "%-18s" label) :help-echo help)
     (vui-button "-" :on-click (lambda () (funcall apply-set (1- value))) :help-echo help)
     (vui-text " ")
     (vui-text (constraint-tuner--bar key min max value hexes apply-set))
     (vui-text " ")
     (vui-button "+" :on-click (lambda () (funcall apply-set (1+ value))) :help-echo help)
     (vui-text (format " %4d" value) :face 'bold)
     (when (eq key 'accent-hue)
       (vui-text "  ●" :face (list :foreground (constraint-tuner--hue-color value)))))))

(defun constraint-tuner--hex-p (string)
  "Non-nil when STRING is a #rrggbb color."
  (string-match-p "\\`#[0-9a-fA-F]\\{6\\}\\'" string))

(defun constraint-tuner--report-lines (result)
  "Vnode lines summarizing the contrast checks in RESULT."
  (let* ((report (plist-get result :report))
         (failed (cl-remove-if (lambda (c) (>= (plist-get c :ratio) (plist-get c :target))) report)))
    (list
     (if failed
         (vui-text (format "Contrast: %d of %d checks below target: %s"
                           (length failed) (length report)
                           (mapconcat (lambda (c) (symbol-name (plist-get c :role))) failed ", "))
                   :face 'error)
       (vui-text (format "Contrast: all %d checks reach their targets." (length report)) :face 'success)))))

(defun constraint-tuner--swatch-row (result)
  "A row of colored chips with hex and ratio for the main roles in RESULT."
  (let ((hexes (plist-get result :hexes))
        (report (plist-get result :report)))
    (mapcar
     (lambda (role)
       (let* ((hex (cdr (assq role hexes)))
              (check (cl-find-if (lambda (c) (eq (plist-get c :role) role)) report))
              (ratio (and check (format "%4.1f:1" (plist-get check :ratio)))))
         (vui-hstack
          :spacing 0
          (vui-text (format " %-9s" role) :face (list :background hex :foreground (constraint-tuner--ink hex)))
          (vui-text (format " %s " hex))
          (vui-text (or ratio "") :face (if (and check (< (plist-get check :ratio) (plist-get check :target)))
                                            'error 'shadow)))))
     '(bg bg-active fg fg-muted keyword function string type constant number error warning success modeline-bg))))

(defun constraint-tuner--history-row (entry index restore)
  "Vnode for history ENTRY at INDEX; RESTORE is called with INDEX."
  (let* ((controls (car entry)) (hexes (cdr entry))
         (chips (mapconcat (lambda (role)
                             (propertize "  " 'face (list :background (cdr (assq role hexes)))))
                           '(bg bg-active keyword function string type constant) "")))
    (vui-hstack
     :spacing 1
     (vui-text chips)
     (vui-text (format "hue %3d  spread %3d  seed %d  %s"
                       (constraint-theme-control controls 'accent-hue)
                       (constraint-theme-control controls 'hue-spread)
                       (constraint-theme-control controls 'seed)
                       (constraint-theme-control controls 'bg)))
     (vui-button "restore" :on-click (lambda () (funcall restore index))))))

(defun constraint-tuner--default-output-path (name)
  "Default file for saving the theme NAME."
  (expand-file-name (format "%s-theme.el" name)
                    (or constraint-tuner-output-directory constraint-tuner--library-directory)))

(vui-defcomponent constraint-tuner-app ()
  :state ((controls (constraint-theme-sanitize constraint-theme-default-controls))
          (history nil)
          (message "Ready. Hover a control for its description.")
          (bg-text (cdr (assq 'bg constraint-theme-default-controls)))
          (out-path nil))
  :render
  (let* ((result (constraint-theme-solve controls))
         (hexes (plist-get result :hexes))
         (mode (plist-get result :mode))
         (name (plist-get result :name))
         (path (or out-path (constraint-tuner--default-output-path name)))
         ;; Bar keymaps run outside the component, so the setter restores its context.
         (set-control (vui-async-callback (key value)
                        (vui-set-state :controls (lambda (old) (constraint-tuner--with old key value)))))
         (remember (lambda ()
                     (vui-set-state :history
                                    (lambda (old)
                                      (let ((entry (cons controls hexes)))
                                        (seq-take (cons entry (cl-remove-if
                                                               (lambda (e) (equal (car e) controls)) old))
                                                  constraint-tuner--history-limit)))))))
    (vui-use-effect (controls)
      (constraint-tuner--show-preview hexes mode)
      nil)
    (vui-vstack
     (vui-text "Constraint Theme Tuner" :face 'bold)
     (vui-text name :face 'font-lock-keyword-face)
     (vui-text (format "%s theme · background %s" mode (cdr (assq 'bg controls))) :face 'shadow)
     (vui-newline)
     (vui-text message :face 'font-lock-doc-face)
     (vui-newline)
     ;; Background
     (vui-hstack
      :spacing 1
      (vui-text (format "%-18s" "Background") :help-echo (cdr (assq 'bg constraint-theme-control-help)))
      (vui-field :value bg-text :size 8
                 :on-change (lambda (v)
                              (vui-set-state :bg-text v)
                              (when (constraint-tuner--hex-p v)
                                (funcall set-control 'bg (downcase v)))))
      (vui-text "  " :face (list :background (cdr (assq 'bg controls))))
      (vui-button "pick…" :on-click
                  (lambda ()
                    (let* ((name (read-color "Background color: "))
                           (rgb (color-values name))
                           (hex (and rgb (format "#%02x%02x%02x" (/ (nth 0 rgb) 257) (/ (nth 1 rgb) 257)
                                                 (/ (nth 2 rgb) 257)))))
                      (when hex
                        (vui-set-state :bg-text hex)
                        (funcall set-control 'bg hex))))))
     (apply #'vui-hstack
            :spacing 1
            (mapcar (lambda (preset)
                      (vui-button (car preset)
                                  :face (list :background (cdr preset) :foreground (constraint-tuner--ink (cdr preset))
                                              :box '(:line-width 1 :color "gray50"))
                                  :no-decoration t
                                  :on-click (lambda ()
                                              (vui-set-state :bg-text (cdr preset))
                                              (funcall set-control 'bg (cdr preset)))))
                    constraint-theme-bg-presets))
     (vui-newline)
     ;; Sliders
     (apply #'vui-vstack
            (mapcar (lambda (spec) (constraint-tuner--slider-row spec controls hexes set-control))
                    constraint-theme-sliders))
     (vui-hstack
      :spacing 0
      (vui-text (format "%-18s" "Seed") :help-echo (cdr (assq 'seed constraint-theme-control-help)))
      (vui-button "-" :on-click (lambda () (funcall set-control 'seed (1- (constraint-theme-control controls 'seed)))))
      (vui-text (format " %8d " (constraint-theme-control controls 'seed)) :face 'bold)
      (vui-button "+" :on-click (lambda () (funcall set-control 'seed (1+ (constraint-theme-control controls 'seed))))))
     (vui-newline)
     ;; Actions
     (vui-hstack
      :spacing 1
      (vui-button "Randomize"
                  :help-echo "New seed, small moves in Accent hue, Hue spread and Depth. The previous theme goes to the history."
                  :on-click (lambda ()
                              (funcall remember)
                              (vui-set-state :controls (constraint-theme-randomize controls))
                              (vui-set-state :message "Randomized. The previous theme is in the history.")))
      (vui-button "Pin"
                  :help-echo "Add the current theme to the history."
                  :on-click (lambda ()
                              (funcall remember)
                              (vui-set-state :message "Added to the history.")))
      (vui-button "Quit" :help-echo "Close the tuner and the preview. The applied Emacs theme stays."
                  :on-click #'constraint-tuner-quit)
      (vui-button "Reset"
                  :on-click (lambda ()
                              (let ((defaults (constraint-theme-sanitize constraint-theme-default-controls)))
                                (vui-set-state :bg-text (cdr (assq 'bg defaults)))
                                (vui-set-state :controls defaults)
                                (vui-set-state :message "Back to the default settings.")))))
     (vui-hstack
      :spacing 1
      (vui-button "Apply to Emacs" :face 'success
                  :help-echo "Load this theme into this Emacs now."
                  :on-click (lambda ()
                              (let ((applied (constraint-tuner-apply name (plist-get result :elisp))))
                                (vui-set-state :message (format "Applied %s to Emacs." applied)))))
      (vui-button "Revert Emacs theme"
                  :help-echo "Switch back to the themes that were active before the first apply."
                  :on-click (lambda ()
                              (vui-set-state :message
                                             (if (constraint-tuner-revert)
                                                 "Restored the themes Emacs had before."
                                               "Nothing to revert: no theme was applied yet.")))))
     (vui-hstack
      :spacing 1
      (vui-text "Save to")
      (vui-field :value path :size 48 :on-change (lambda (v) (vui-set-state :out-path v)))
      (vui-button "Save"
                  :on-click (lambda ()
                              (let ((file (expand-file-name path)))
                                (with-temp-file file (insert (plist-get result :elisp)))
                                (vui-set-state :message (format "Wrote %s" file))))))
     (vui-newline)
     ;; Checks
     (apply #'vui-vstack (constraint-tuner--report-lines result))
     (apply #'vui-vstack
            (mapcar (lambda (note) (vui-text (concat "• " note) :face 'warning)) (plist-get result :notes)))
     (vui-newline)
     (apply #'vui-vstack (constraint-tuner--swatch-row result))
     (when history
       (vui-vstack
        (vui-newline)
        (vui-text "History" :face 'bold)
        (apply #'vui-vstack
               (cl-loop for entry in history for i from 0
                        collect (constraint-tuner--history-row
                                 entry i
                                 (lambda (index)
                                   (let ((chosen (nth index history)))
                                     (when chosen
                                       (vui-set-state :bg-text (cdr (assq 'bg (car chosen))))
                                       (vui-set-state :controls (car chosen))
                                       (vui-set-state :message "Restored from history."))))))))))))

;;;; Closing

(defun constraint-tuner--close-buffer (name)
  "Delete the windows of the buffer called NAME, then kill it."
  (when-let* ((buffer (get-buffer name)))
    (dolist (window (get-buffer-window-list buffer nil t))
      (unless (one-window-p t (window-frame window))
        (delete-window window)))
    (let ((kill-buffer-query-functions nil))
      (kill-buffer buffer))))

(defun constraint-tuner--close-orphan-preview (&rest _)
  "Close the preview when the controls buffer is no longer shown in any window.
Runs from `window-state-change-functions'.  Nothing happens when both buffers
are hidden at once, for example after switching to another tab."
  (let ((controls (get-buffer constraint-tuner-buffer-name))
        (preview (get-buffer constraint-tuner-preview-buffer-name)))
    (when (and controls preview
               (not (get-buffer-window controls t))
               (get-buffer-window preview t))
      (constraint-tuner--close-buffer constraint-tuner-preview-buffer-name))))

(defun constraint-tuner--close-preview ()
  "Close the preview buffer.  Runs when the controls buffer is killed."
  (remove-hook 'window-state-change-functions #'constraint-tuner--close-orphan-preview)
  (constraint-tuner--close-buffer constraint-tuner-preview-buffer-name))

;;;###autoload
(defun constraint-tuner-quit ()
  "Close the tuner and its preview: delete their windows and kill both buffers.
The applied Emacs theme stays; use \"Revert Emacs theme\" first to undo it."
  (interactive)
  (constraint-tuner--close-buffer constraint-tuner-preview-buffer-name)
  (constraint-tuner--close-buffer constraint-tuner-buffer-name))

(defvar constraint-tuner-mode-map
  (let ((map (make-sparse-keymap)))
    (define-key map (kbd "C-c C-q") #'constraint-tuner-quit)
    map)
  "Keys available in the tuner buffer.")

;;;###autoload
(defun constraint-tuner ()
  "Open the theme tuner: a controls buffer and a preview buffer side by side.
Quit with the Quit button, \\[constraint-tuner-quit], or q in the preview.
Killing the controls buffer, or closing its window, also closes the preview."
  (interactive)
  (vui-mount (vui-component 'constraint-tuner-app) constraint-tuner-buffer-name)
  (with-current-buffer constraint-tuner-buffer-name
    (use-local-map (make-composed-keymap constraint-tuner-mode-map (current-local-map)))
    (add-hook 'kill-buffer-hook #'constraint-tuner--close-preview nil t))
  (add-hook 'window-state-change-functions #'constraint-tuner--close-orphan-preview))

(provide 'constraint-tuner)
;;; constraint-tuner.el ends here
