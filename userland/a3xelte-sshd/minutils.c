/*
 * Minimal single-file replacements for the POSIX tools the iOS 16.7.16 root
 * image does not ship (it has only /bin/df and /bin/ps).  The same source is
 * compiled once per tool with -DTOOL_<NAME>; see build.sh.  Only libSystem is
 * used, so the result runs on the A3XELTE port unchanged.
 *
 * Not a full POSIX implementation: the options the A3XELTE bring-up needs
 * (recursive copy/remove, octal chmod, symlinks, signals, sysctl-based
 * killall).
 */
#define _DARWIN_C_SOURCE

#include <sys/param.h>
#include <sys/stat.h>
#include <sys/sysctl.h>
#include <sys/time.h>
#include <sys/types.h>
#include <sys/utsname.h>

#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <limits.h>
#include <pwd.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <time.h>
#include <unistd.h>
#include <utime.h>

static const char *g_prog = "a3util";

static void
fail(const char *fmt, ...)
{
	va_list ap;

	fprintf(stderr, "%s: ", g_prog);
	va_start(ap, fmt);
	vfprintf(stderr, fmt, ap);
	va_end(ap);
	fputc('\n', stderr);
}

static void *
xmalloc(size_t n)
{
	void *p = malloc(n ? n : 1);

	if (p == NULL) {
		fail("out of memory");
		exit(1);
	}
	return (p);
}

static char *
join_path(const char *dir, const char *name)
{
	size_t dl = strlen(dir), nl = strlen(name);
	int slash = dl > 0 && dir[dl - 1] != '/';
	char *p = xmalloc(dl + nl + 2);

	memcpy(p, dir, dl);
	if (slash)
		p[dl++] = '/';
	memcpy(p + dl, name, nl + 1);
	return (p);
}

static void
mode_string(mode_t m, char out[11])
{
	static const char rwx[] = "rwxrwxrwx";
	int i;

	switch (m & S_IFMT) {
	case S_IFDIR:  out[0] = 'd'; break;
	case S_IFLNK:  out[0] = 'l'; break;
	case S_IFCHR:  out[0] = 'c'; break;
	case S_IFBLK:  out[0] = 'b'; break;
	case S_IFIFO:  out[0] = 'p'; break;
	case S_IFSOCK: out[0] = 's'; break;
	default:       out[0] = '-'; break;
	}
	for (i = 0; i < 9; i++)
		out[i + 1] = (m & (1 << (8 - i))) ? rwx[i] : '-';
	if (m & S_ISUID)
		out[3] = (m & S_IXUSR) ? 's' : 'S';
	if (m & S_ISGID)
		out[6] = (m & S_IXGRP) ? 's' : 'S';
	if (m & S_ISVTX)
		out[9] = (m & S_IXOTH) ? 't' : 'T';
	out[10] = '\0';
}

#if defined(TOOL_LS)
static int ls_all, ls_almost, ls_long, ls_dir_itself;

static void
ls_print(const char *path, const char *name, int is_arg)
{
	struct stat st;

	if (!ls_long) {
		printf("%s\n", name);
		return;
	}
	if (lstat(path, &st) != 0) {
		fail("%s: %s", path, strerror(errno));
		return;
	}
	{
		char mode[11], when[64];
		struct passwd *pw = getpwuid(st.st_uid);
		struct group *gr = getgrgid(st.st_gid);
		struct tm tm;

		mode_string(st.st_mode, mode);
		localtime_r(&st.st_mtime, &tm);
		strftime(when, sizeof(when), "%b %e %H:%M", &tm);
		printf("%s %3d %-8s %-8s %8lld %s %s",
		    mode, (int)st.st_nlink,
		    pw ? pw->pw_name : "?", gr ? gr->gr_name : "?",
		    (long long)st.st_size, when, name);
	}
	if (S_ISLNK(st.st_mode)) {
		char buf[PATH_MAX];
		ssize_t n = readlink(path, buf, sizeof(buf) - 1);

		if (n > 0) {
			buf[n] = '\0';
			printf(" -> %s", buf);
		}
	}
	putchar('\n');
	(void)is_arg;
}

static int
cmp_name(const void *a, const void *b)
{
	return (strcmp(*(char *const *)a, *(char *const *)b));
}

static void
ls_dir(const char *dir, int header)
{
	DIR *dp;
	struct dirent *de;
	char **names = NULL;
	size_t n = 0, cap = 0, i;

	dp = opendir(dir);
	if (dp == NULL) {
		fail("%s: %s", dir, strerror(errno));
		return;
	}
	while ((de = readdir(dp)) != NULL) {
		if (!ls_all) {
			if (de->d_name[0] == '.')
				continue;
		} else if (!ls_almost &&
		    (strcmp(de->d_name, ".") == 0 ||
		     strcmp(de->d_name, "..") == 0)) {
			continue;
		}
		if (n == cap) {
			cap = cap ? cap * 2 : 32;
			names = realloc(names, cap * sizeof(*names));
			if (names == NULL) {
				fail("out of memory");
				exit(1);
			}
		}
		names[n++] = strdup(de->d_name);
	}
	closedir(dp);
	qsort(names, n, sizeof(*names), cmp_name);
	if (header)
		printf("%s:\n", dir);
	for (i = 0; i < n; i++) {
		char *full = join_path(dir, names[i]);

		ls_print(full, names[i], 0);
		free(full);
		free(names[i]);
	}
	free(names);
}
#endif

#if defined(TOOL_CP) || defined(TOOL_MV)
static int
copy_file(const char *src, const char *dst, int preserve)
{
	struct stat st;
	char buf[65536];
	ssize_t n;
	int in, out;

	if (lstat(src, &st) != 0) {
		fail("%s: %s", src, strerror(errno));
		return (1);
	}
	if (S_ISLNK(st.st_mode)) {
		char target[PATH_MAX];
		ssize_t l = readlink(src, target, sizeof(target) - 1);

		if (l < 0) {
			fail("%s: %s", src, strerror(errno));
			return (1);
		}
		target[l] = '\0';
		unlink(dst);
		if (symlink(target, dst) != 0) {
			fail("%s: %s", dst, strerror(errno));
			return (1);
		}
		return (0);
	}
	if (!S_ISREG(st.st_mode)) {
		fail("%s: not a regular file", src);
		return (1);
	}
	in = open(src, O_RDONLY);
	if (in < 0) {
		fail("%s: %s", src, strerror(errno));
		return (1);
	}
	out = open(dst, O_WRONLY | O_CREAT | O_TRUNC, st.st_mode & 07777);
	if (out < 0) {
		fail("%s: %s", dst, strerror(errno));
		close(in);
		return (1);
	}
	while ((n = read(in, buf, sizeof(buf))) > 0) {
		ssize_t off = 0;

		while (off < n) {
			ssize_t w = write(out, buf + off, (size_t)(n - off));
			if (w <= 0) {
				fail("%s: %s", dst, strerror(errno));
				close(in);
				close(out);
				return (1);
			}
			off += w;
		}
	}
	if (n < 0) {
		fail("%s: %s", src, strerror(errno));
		close(in);
		close(out);
		return (1);
	}
	close(in);
	close(out);
	if (preserve) {
		struct timeval tv[2];

		tv[0].tv_sec = st.st_atime;
		tv[0].tv_usec = 0;
		tv[1].tv_sec = st.st_mtime;
		tv[1].tv_usec = 0;
		chmod(dst, st.st_mode & 07777);
		utimes(dst, tv);
	}
	return (0);
}

static int copy_tree(const char *, const char *, int, int);

static int
copy_dir(const char *src, const char *dst, int recursive, int preserve)
{
	DIR *dp;
	struct dirent *de;
	struct stat st;

	if (!recursive) {
		fail("%s: is a directory", src);
		return (1);
	}
	if (stat(dst, &st) != 0) {
		if (mkdir(dst, 0777) != 0) {
			fail("%s: %s", dst, strerror(errno));
			return (1);
		}
	} else if (!S_ISDIR(st.st_mode)) {
		fail("%s: not a directory", dst);
		return (1);
	}
	dp = opendir(src);
	if (dp == NULL) {
		fail("%s: %s", src, strerror(errno));
		return (1);
	}
	while ((de = readdir(dp)) != NULL) {
		char *from, *to;
		int rc;

		if (strcmp(de->d_name, ".") == 0 ||
		    strcmp(de->d_name, "..") == 0)
			continue;
		from = join_path(src, de->d_name);
		to = join_path(dst, de->d_name);
		rc = copy_tree(from, to, recursive, preserve);
		free(from);
		free(to);
		if (rc != 0) {
			closedir(dp);
			return (rc);
		}
	}
	closedir(dp);
	if (preserve) {
		struct stat s;

		if (stat(src, &s) == 0)
			chmod(dst, s.st_mode & 07777);
	}
	return (0);
}

static int
copy_tree(const char *src, const char *dst, int recursive, int preserve)
{
	struct stat st;

	if (lstat(src, &st) != 0) {
		fail("%s: %s", src, strerror(errno));
		return (1);
	}
	if (S_ISDIR(st.st_mode))
		return (copy_dir(src, dst, recursive, preserve));
	return (copy_file(src, dst, preserve));
}
#endif

#if defined(TOOL_RM) || defined(TOOL_MV)
static int
remove_tree(const char *path, int force)
{
	struct stat st;

	if (lstat(path, &st) != 0) {
		if (force && errno == ENOENT)
			return (0);
		fail("%s: %s", path, strerror(errno));
		return (1);
	}
	if (S_ISDIR(st.st_mode)) {
		DIR *dp = opendir(path);
		struct dirent *de;
		int rc = 0;

		if (dp == NULL) {
			fail("%s: %s", path, strerror(errno));
			return (1);
		}
		while ((de = readdir(dp)) != NULL) {
			char *child;
			int r;

			if (strcmp(de->d_name, ".") == 0 ||
			    strcmp(de->d_name, "..") == 0)
				continue;
			child = join_path(path, de->d_name);
			r = remove_tree(child, force);
			free(child);
			if (r != 0)
				rc = r;
		}
		closedir(dp);
		if (rmdir(path) != 0) {
			fail("%s: %s", path, strerror(errno));
			return (1);
		}
		return (rc);
	}
	if (unlink(path) != 0) {
		if (force && errno == ENOENT)
			return (0);
		fail("%s: %s", path, strerror(errno));
		return (1);
	}
	return (0);
}
#endif

#if defined(TOOL_LS)
int
main(int argc, char **argv)
{
	int i, header, npaths;

	g_prog = "ls";
	for (i = 1; i < argc && argv[i][0] == '-' && argv[i][1] != '\0'; i++) {
		char *p;

		for (p = argv[i] + 1; *p; p++) {
			switch (*p) {
			case 'a': ls_all = 1; break;
			case 'A': ls_all = 1; ls_almost = 1; break;
			case 'l': ls_long = 1; break;
			case 'd': ls_dir_itself = 1; break;
			case '1': break;
			default:
				fail("unknown option -%c", *p);
				return (1);
			}
		}
	}
	npaths = argc - i;
	if (npaths == 0) {
		static char *dot[] = { "." };

		argv = dot;
		argc = 1;
		i = 0;
		npaths = 1;
	}
	header = npaths > 1;
	for (; i < argc; i++) {
		struct stat st;

		if (lstat(argv[i], &st) != 0) {
			fail("%s: %s", argv[i], strerror(errno));
			continue;
		}
		if (S_ISDIR(st.st_mode) && !ls_dir_itself)
			ls_dir(argv[i], header);
		else
			ls_print(argv[i], argv[i], 1);
	}
	return (0);
}
#endif

#if defined(TOOL_CP)
int
main(int argc, char **argv)
{
	int recursive = 0, preserve = 0, force = 0;
	int i, n;

	g_prog = "cp";
	for (i = 1; i < argc && argv[i][0] == '-' && argv[i][1] != '\0'; i++) {
		char *p;

		for (p = argv[i] + 1; *p; p++) {
			switch (*p) {
			case 'r': case 'R': recursive = 1; break;
			case 'p': preserve = 1; break;
			case 'f': force = 1; break;
			case 'v': break;
			default:
				fail("unknown option -%c", *p);
				return (1);
			}
		}
	}
	n = argc - i;
	if (n < 2) {
		fail("usage: cp [-R] [-p] [-f] source ... target");
		return (1);
	}
	if (n > 2) {
		struct stat st;

		if (stat(argv[argc - 1], &st) != 0 || !S_ISDIR(st.st_mode)) {
			fail("%s: not a directory", argv[argc - 1]);
			return (1);
		}
	}
	for (; i < argc - 1; i++) {
		const char *dst = argv[argc - 1];

		if (n > 2) {
			char *base = strrchr(argv[i], '/');
			char *to = join_path(dst, base ? base + 1 : argv[i]);
			int rc = copy_tree(argv[i], to, recursive, preserve);

			free(to);
			if (rc != 0)
				return (rc);
		} else if (force) {
			unlink(dst);
			if (copy_tree(argv[i], dst, recursive, preserve) != 0)
				return (1);
		} else if (copy_tree(argv[i], dst, recursive, preserve) != 0) {
			return (1);
		}
	}
	return (0);
}
#endif

#if defined(TOOL_MV)
int
main(int argc, char **argv)
{
	int force = 0, i, n;

	g_prog = "mv";
	for (i = 1; i < argc && argv[i][0] == '-' && argv[i][1] != '\0'; i++) {
		char *p;

		for (p = argv[i] + 1; *p; p++) {
			switch (*p) {
			case 'f': force = 1; break;
			case 'v': break;
			default:
				fail("unknown option -%c", *p);
				return (1);
			}
		}
	}
	n = argc - i;
	if (n < 2) {
		fail("usage: mv [-f] source ... target");
		return (1);
	}
	for (; i < argc - 1; i++) {
		struct stat st;
		const char *dst = argv[argc - 1];
		char *to = NULL;

		if (stat(dst, &st) == 0 && S_ISDIR(st.st_mode)) {
			char *base = strrchr(argv[i], '/');

			to = join_path(dst, base ? base + 1 : argv[i]);
			dst = to;
		}
		if (force)
			remove_tree(dst, 1);
		if (rename(argv[i], dst) != 0) {
			if (errno != EXDEV) {
				fail("%s -> %s: %s", argv[i], dst,
				    strerror(errno));
				free(to);
				return (1);
			}
			if (copy_tree(argv[i], dst, 1, 1) != 0 ||
			    remove_tree(argv[i], 0) != 0) {
				free(to);
				return (1);
			}
		}
		free(to);
	}
	return (0);
}
#endif

#if defined(TOOL_RM)
int
main(int argc, char **argv)
{
	int recursive = 0, force = 0;
	int i, rc = 0;

	g_prog = "rm";
	for (i = 1; i < argc && argv[i][0] == '-' && argv[i][1] != '\0'; i++) {
		char *p;

		for (p = argv[i] + 1; *p; p++) {
			switch (*p) {
			case 'r': case 'R': recursive = 1; break;
			case 'f': force = 1; break;
			case 'v': break;
			default:
				fail("unknown option -%c", *p);
				return (1);
			}
		}
	}
	if (i == argc) {
		if (!force) {
			fail("usage: rm [-rf] file ...");
			return (1);
		}
		return (0);
	}
	for (; i < argc; i++) {
		struct stat st;

		if (lstat(argv[i], &st) == 0 && S_ISDIR(st.st_mode) &&
		    !recursive) {
			fail("%s: is a directory", argv[i]);
			rc = 1;
			continue;
		}
		if (remove_tree(argv[i], force) != 0)
			rc = 1;
	}
	return (rc);
}
#endif

#if defined(TOOL_CAT)
int
main(int argc, char **argv)
{
	int i, rc = 0;

	g_prog = "cat";
	if (argc == 1) {
		char buf[65536];
		ssize_t n;

		while ((n = read(STDIN_FILENO, buf, sizeof(buf))) > 0)
			if (write(STDOUT_FILENO, buf, (size_t)n) < 0)
				return (1);
		return (n < 0 ? 1 : 0);
	}
	for (i = 1; i < argc; i++) {
		int fd = open(argv[i], O_RDONLY);
		char buf[65536];
		ssize_t n;

		if (fd < 0) {
			fail("%s: %s", argv[i], strerror(errno));
			rc = 1;
			continue;
		}
		while ((n = read(fd, buf, sizeof(buf))) > 0) {
			ssize_t off = 0;

			while (off < n) {
				ssize_t w = write(STDOUT_FILENO, buf + off,
				    (size_t)(n - off));
				if (w <= 0) {
					fail("stdout: %s", strerror(errno));
					close(fd);
					return (1);
				}
				off += w;
			}
		}
		if (n < 0) {
			fail("%s: %s", argv[i], strerror(errno));
			rc = 1;
		}
		close(fd);
	}
	return (rc);
}
#endif

#if defined(TOOL_MKDIR)
static int
mkdir_p(const char *path, mode_t mode)
{
	char *copy = strdup(path), *p;
	int rc = 0;

	if (copy == NULL)
		return (1);
	for (p = copy + 1; *p; p++) {
		if (*p != '/')
			continue;
		*p = '\0';
		if (mkdir(copy, mode) != 0 && errno != EEXIST) {
			fail("%s: %s", copy, strerror(errno));
			rc = 1;
			break;
		}
		*p = '/';
	}
	if (rc == 0 && mkdir(copy, mode) != 0 && errno != EEXIST) {
		fail("%s: %s", copy, strerror(errno));
		rc = 1;
	}
	free(copy);
	return (rc);
}

int
main(int argc, char **argv)
{
	int parents = 0, i;
	mode_t mode = 0777;

	g_prog = "mkdir";
	for (i = 1; i < argc && argv[i][0] == '-' && argv[i][1] != '\0'; i++) {
		if (strcmp(argv[i], "-p") == 0)
			parents = 1;
		else if (strcmp(argv[i], "-m") == 0 && i + 1 < argc) {
			mode = (mode_t)strtol(argv[++i], NULL, 8);
		} else {
			fail("unknown option %s", argv[i]);
			return (1);
		}
	}
	if (i == argc) {
		fail("usage: mkdir [-p] [-m mode] directory ...");
		return (1);
	}
	for (; i < argc; i++) {
		if (parents) {
			if (mkdir_p(argv[i], mode) != 0)
				return (1);
		} else if (mkdir(argv[i], mode) != 0) {
			fail("%s: %s", argv[i], strerror(errno));
			return (1);
		}
	}
	return (0);
}
#endif

#if defined(TOOL_CHMOD)
static int
chmod_tree(const char *path, mode_t mode)
{
	struct stat st;
	int rc = 0;

	if (chmod(path, mode) != 0) {
		fail("%s: %s", path, strerror(errno));
		rc = 1;
	}
	if (lstat(path, &st) == 0 && S_ISDIR(st.st_mode)) {
		DIR *dp = opendir(path);
		struct dirent *de;

		if (dp == NULL)
			return (1);
		while ((de = readdir(dp)) != NULL) {
			char *child;

			if (strcmp(de->d_name, ".") == 0 ||
			    strcmp(de->d_name, "..") == 0)
				continue;
			child = join_path(path, de->d_name);
			if (chmod_tree(child, mode) != 0)
				rc = 1;
			free(child);
		}
		closedir(dp);
	}
	return (rc);
}

int
main(int argc, char **argv)
{
	int recursive = 0, i;
	mode_t mode;
	char *end;

	g_prog = "chmod";
	if (argc > 1 && strcmp(argv[1], "-R") == 0) {
		recursive = 1;
		i = 2;
	} else {
		i = 1;
	}
	if (i + 1 > argc - 1) {
		fail("usage: chmod [-R] mode file ...");
		return (1);
	}
	mode = (mode_t)strtol(argv[i], &end, 8);
	if (*end != '\0') {
		fail("%s: not an octal mode", argv[i]);
		return (1);
	}
	for (i++; i < argc; i++) {
		if (recursive) {
			if (chmod_tree(argv[i], mode) != 0)
				return (1);
		} else if (chmod(argv[i], mode) != 0) {
			fail("%s: %s", argv[i], strerror(errno));
			return (1);
		}
	}
	return (0);
}
#endif

#if defined(TOOL_LN)
int
main(int argc, char **argv)
{
	int symbolic = 0, force = 0, i, n;

	g_prog = "ln";
	for (i = 1; i < argc && argv[i][0] == '-' && argv[i][1] != '\0'; i++) {
		char *p;

		for (p = argv[i] + 1; *p; p++) {
			switch (*p) {
			case 's': symbolic = 1; break;
			case 'f': force = 1; break;
			case 'v': break;
			default:
				fail("unknown option -%c", *p);
				return (1);
			}
		}
	}
	n = argc - i;
	if (n != 2) {
		fail("usage: ln [-s] [-f] target linkname");
		return (1);
	}
	if (force)
		unlink(argv[i + 1]);
	if (symbolic) {
		if (symlink(argv[i], argv[i + 1]) != 0) {
			fail("%s: %s", argv[i + 1], strerror(errno));
			return (1);
		}
	} else if (link(argv[i], argv[i + 1]) != 0) {
		fail("%s: %s", argv[i + 1], strerror(errno));
		return (1);
	}
	return (0);
}
#endif

#if defined(TOOL_KILL) || defined(TOOL_KILLALL)
static const struct {
	const char *name;
	int num;
} signals[] = {
	{ "HUP", SIGHUP }, { "INT", SIGINT }, { "QUIT", SIGQUIT },
	{ "ILL", SIGILL }, { "TRAP", SIGTRAP }, { "ABRT", SIGABRT },
	{ "BUS", SIGBUS }, { "FPE", SIGFPE }, { "KILL", SIGKILL },
	{ "USR1", SIGUSR1 }, { "SEGV", SIGSEGV }, { "USR2", SIGUSR2 },
	{ "PIPE", SIGPIPE }, { "ALRM", SIGALRM }, { "TERM", SIGTERM },
	{ "CHLD", SIGCHLD }, { "CONT", SIGCONT }, { "STOP", SIGSTOP },
	{ "TSTP", SIGTSTP }, { "TTIN", SIGTTIN }, { "TTOU", SIGTTOU },
	{ "URG", SIGURG }, { "XCPU", SIGXCPU }, { "XFSZ", SIGXFSZ },
	{ "VTALRM", SIGVTALRM }, { "PROF", SIGPROF }, { "WINCH", SIGWINCH },
#ifdef SIGINFO
	{ "INFO", SIGINFO },
#endif
};

static int
parse_signal(const char *s)
{
	size_t i;
	char *end;
	long v;

	if (s == NULL || *s == '\0')
		return (SIGTERM);
	for (i = 0; i < sizeof(signals) / sizeof(signals[0]); i++)
		if (strcasecmp(s, signals[i].name) == 0 ||
		    (s[0] == 'S' && strcasecmp(s + 1, signals[i].name) == 0))
			return (signals[i].num);
	v = strtol(s, &end, 10);
	return (*end == '\0') ? (int)v : -1;
}
#endif

#if defined(TOOL_KILL)
int
main(int argc, char **argv)
{
	int sig = SIGTERM, i, rc = 0;

	g_prog = "kill";
	i = 1;
	if (i < argc && strcmp(argv[i], "-l") == 0) {
		size_t k;

		for (k = 0; k < sizeof(signals) / sizeof(signals[0]); k++)
			printf("%s%c", signals[k].name,
			    k + 1 == sizeof(signals) / sizeof(signals[0]) ?
			    '\n' : ' ');
		return (0);
	}
	if (i < argc && strcmp(argv[i], "-s") == 0 && i + 1 < argc) {
		sig = parse_signal(argv[i + 1]);
		i += 2;
	} else if (i < argc && argv[i][0] == '-' && argv[i][1] != '\0') {
		sig = parse_signal(argv[i] + 1);
		i++;
	}
	if (sig < 0) {
		fail("unknown signal");
		return (1);
	}
	if (i == argc) {
		fail("usage: kill [-signal] pid ...");
		return (1);
	}
	for (; i < argc; i++) {
		char *end;
		long pid = strtol(argv[i], &end, 10);

		if (*end != '\0' || kill((pid_t)pid, sig) != 0) {
			fail("%s: %s", argv[i], strerror(errno));
			rc = 1;
		}
	}
	return (rc);
}
#endif

#if defined(TOOL_KILLALL)
int
main(int argc, char **argv)
{
	int sig = SIGTERM, i, found;
	int mib[4] = { CTL_KERN, KERN_PROC, KERN_PROC_ALL, 0 };
	size_t len = 0;
	char *buf;
	struct kinfo_proc *kp;
	size_t n, k;

	g_prog = "killall";
	i = 1;
	if (i < argc && strcmp(argv[i], "-s") == 0 && i + 1 < argc) {
		sig = parse_signal(argv[i + 1]);
		i += 2;
	} else if (i < argc && argv[i][0] == '-' && argv[i][1] != '\0') {
		sig = parse_signal(argv[i] + 1);
		i++;
	}
	if (sig < 0) {
		fail("unknown signal");
		return (1);
	}
	if (i == argc) {
		fail("usage: killall [-signal] name ...");
		return (1);
	}
	if (sysctl(mib, 4, NULL, &len, NULL, 0) != 0) {
		fail("sysctl: %s", strerror(errno));
		return (1);
	}
	buf = xmalloc(len);
	if (sysctl(mib, 4, buf, &len, NULL, 0) != 0) {
		fail("sysctl: %s", strerror(errno));
		free(buf);
		return (1);
	}
	n = len / sizeof(struct kinfo_proc);
	kp = (struct kinfo_proc *)buf;
	found = 0;
	for (; i < argc; i++) {
		int hit = 0;

		for (k = 0; k < n; k++) {
			if (strcmp(kp[k].kp_proc.p_comm, argv[i]) != 0)
				continue;
			hit = 1;
			if (kill(kp[k].kp_proc.p_pid, sig) != 0) {
				fail("%s (%d): %s", argv[i],
				    kp[k].kp_proc.p_pid, strerror(errno));
			}
		}
		if (!hit) {
			fail("no matching process: %s", argv[i]);
		} else {
			found = 1;
		}
	}
	free(buf);
	return (found ? 0 : 1);
}
#endif

#if defined(TOOL_UNAME)
int
main(int argc, char **argv)
{
	struct utsname u;
	int i, all = 0, rc = 0;
	int s = 0, n = 0, r = 0, v = 0, m = 0;

	g_prog = "uname";
	if (uname(&u) != 0) {
		fail("uname: %s", strerror(errno));
		return (1);
	}
	for (i = 1; i < argc; i++) {
		char *p;

		if (argv[i][0] != '-') {
			fail("unknown argument %s", argv[i]);
			return (1);
		}
		for (p = argv[i] + 1; *p; p++) {
			switch (*p) {
			case 'a': all = 1; break;
			case 's': s = 1; break;
			case 'n': n = 1; break;
			case 'r': r = 1; break;
			case 'v': v = 1; break;
			case 'm': m = 1; break;
			default:
				fail("unknown option -%c", *p);
				return (1);
			}
		}
	}
	if (all || (!s && !n && !r && !v && !m))
		s = 1;
	if (all || n)
		printf("%s %s", s ? u.sysname : "", u.nodename);
	if (all || r)
		printf("%s%s", (all || n || s) ? " " : "", u.release);
	if (all || v)
		printf("%s%s", (all || n || s || r) ? " " : "", u.version);
	if (all || m)
		printf("%s%s", (all || n || s || r || v) ? " " : "", u.machine);
	printf("\n");
	return (rc);
}
#endif

#if !defined(TOOL_LS) && !defined(TOOL_CP) && !defined(TOOL_MV) && \
    !defined(TOOL_RM) && !defined(TOOL_CAT) && !defined(TOOL_MKDIR) && \
    !defined(TOOL_CHMOD) && !defined(TOOL_LN) && !defined(TOOL_KILL) && \
    !defined(TOOL_KILLALL) && !defined(TOOL_UNAME)
#error "compile with -DTOOL_<NAME>"
#endif
