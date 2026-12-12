CC     = clang
CFLAGS = -O3 -Wall -Wextra -std=c11 -s
TARGET = nfing

all: $(TARGET)

$(TARGET): nfing.c
	$(CC) $(CFLAGS) -o $@ nfing.c

clean:
	rm -f $(TARGET)

size: $(TARGET)
	@ls -lh $(TARGET) | awk '{print "Binary:", $$5}'

.PHONY: all clean size
