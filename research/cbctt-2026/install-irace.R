args <- commandArgs(trailingOnly = TRUE)
root <- normalizePath(args[[1]], mustWork = TRUE)
lib <- file.path(root, 'r-library')
dir.create(lib, recursive = TRUE, showWarnings = FALSE)
.libPaths(c(lib, .libPaths()))
deps <- c('R6', 'codetools', 'data.table', 'fs', 'matrixStats', 'spacefillr', 'withr')
missing <- deps[!vapply(deps, requireNamespace, logical(1), quietly = TRUE)]
if (length(missing)) {
  options(timeout = 300)
  install.packages(missing, lib = lib, repos = 'https://cloud.r-project.org',
                   destdir = file.path(root, 'downloads'), Ncpus = 2)
}
if (!all(vapply(deps, requireNamespace, logical(1), quietly = TRUE))) {
  stop('An irace dependency did not install; see installation output.')
}
if (!requireNamespace('irace', quietly = TRUE) || packageVersion('irace') != '4.2.0') {
  install.packages(file.path(root, 'downloads', 'irace_4.2.0.tar.gz'),
                   lib = lib, repos = NULL, type = 'source')
}
stopifnot(requireNamespace('irace', quietly = TRUE), packageVersion('irace') == '4.2.0')
installed <- installed.packages(lib.loc = lib)
write.table(installed[, c('Package', 'Version')], file.path(root, 'build', 'r-packages.tsv'),
            quote = FALSE, sep = '\t', row.names = FALSE)
cat('irace', as.character(packageVersion('irace')), 'ready in', lib, '\n')
