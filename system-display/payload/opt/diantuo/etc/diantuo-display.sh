# Display-only helpers. Remove aliases before Bash parses the function definitions.
case $- in
  *i*) unalias cat grep 2>/dev/null || : ;;
esac
case $- in
  *i*)
    function cat { /opt/diantuo/bin/cat "$@"; }
    function grep { /opt/diantuo/bin/grep --color=auto "$@"; }
    ;;
esac
