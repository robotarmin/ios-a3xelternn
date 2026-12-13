/*
 * ptytest - print what /dev/ptmx and the legacy /dev/ptyXX nodes do on the
 * phone.  Built into the SSH artifact for debugging; not installed in the
 * root image.  Run over `ssh root@phone /tmp/ptytest`.
 */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

int
main(void)
{
	char *slave;
	int master, fd, rc;

	errno = 0;
	master = open("/dev/ptmx", O_RDWR | O_NOCTTY);
	printf("open /dev/ptmx: %d errno=%d (%s)\n", master, errno,
	    strerror(errno));
	if (master >= 0) {
		errno = 0;
		rc = grantpt(master);
		printf("grantpt: %d errno=%d (%s)\n", rc, errno,
		    strerror(errno));
		errno = 0;
		rc = unlockpt(master);
		printf("unlockpt: %d errno=%d (%s)\n", rc, errno,
		    strerror(errno));
		errno = 0;
		slave = ptsname(master);
		printf("ptsname: %s errno=%d (%s)\n",
		    slave ? slave : "(null)", errno, strerror(errno));
		if (slave != NULL) {
			errno = 0;
			fd = open(slave, O_RDWR | O_NOCTTY);
			printf("open slave: %d errno=%d (%s)\n", fd, errno,
			    strerror(errno));
			if (fd >= 0)
				close(fd);
		}
		close(master);
	}
	errno = 0;
	fd = open("/dev/ptyp0", O_RDWR | O_NOCTTY);
	printf("open /dev/ptyp0: %d errno=%d (%s)\n", fd, errno,
	    strerror(errno));
	if (fd >= 0)
		close(fd);
	errno = 0;
	fd = open("/dev/ttyp0", O_RDWR | O_NOCTTY);
	printf("open /dev/ttyp0: %d errno=%d (%s)\n", fd, errno,
	    strerror(errno));
	if (fd >= 0)
		close(fd);
	return (0);
}
