package main

/*
 * Adviser Runner
 * This will live on ACP and will be copied up to the user's cluster along with
 * everything else and be used to run their command. It will intercept the exit
 * status and emit:
 *   AdviserRunner::UserJobStatus=S
 * Where S is a string usually SUCCESS or FAILURE but could be other statuses
 * as deemed useful in the future.
 *
 * This will also emit job progress. If the subprocess emits an Adviser progress
 * then this runner will submit that progress back to ACP via API call. If it
 * does not emit progress, the runner may in the future attempt to guess at the
 * progress based on whatever parameters it has. At the very least it may note that
 * CPU time is being expended and report back that the job is using CPU. The format
 * of progress is:
 *   AdviserRunner::UserJobProgress=P
 * Where P is an integer generally from 0-100.
 */

import (
	"bufio"
	"context"
	"fmt"
	"io"
	"os"
	"os/exec"
	"strings"
	"sync"
)

// ExitStatus represents the command's exit status
type ExitStatus string
type ExitMessage string

// the user job may succeed or fail. but also this adviser runner that is
// orchestrating the user job may succeed or fail. these are those.
const (
	JobSuccess    ExitStatus = "SUCCESS"
	JobFailure    ExitStatus = "FAILURE"
	AdvrunSuccess ExitStatus = "ADVRUN Success"
	AdvrunFailure ExitStatus = "ADVRUN Failure"
)

// runCommand executes the given command in a Bash shell, processes output for progress,
// and returns the final exit status.
func runCommand(ctx context.Context, command string) (ExitStatus, ExitMessage, error) {
	// Create a command to run in Bash
	cmd := exec.CommandContext(ctx, "bash", "-c", command)

	// Get both stdout and stderr pipes
	stdout, err := cmd.StdoutPipe()
	if err != nil {
		return AdvrunFailure, "Adviser Runner StdoutPipe() Abend", err
	}

	stderr, err := cmd.StderrPipe()
	if err != nil {
		return AdvrunFailure, "Adviser Runner StderrPipe() Abend", err
	}

	// Start the command
	if err := cmd.Start(); err != nil {
		return AdvrunFailure, "Adviser Runner Start() Abend", err
	}

	// Use a WaitGroup to handle concurrent reading of both streams
	var wg sync.WaitGroup

	// Function to process output from a reader
	processOutput := func(reader io.Reader) {
		defer wg.Done()
		scanner := bufio.NewScanner(reader)
		for scanner.Scan() {
			line := scanner.Text()
			fmt.Println(line) // Echo the output to stdout
		}
	}

	// Start processing both stdout and stderr concurrently
	wg.Add(2)
	go processOutput(stdout)
	go processOutput(stderr)

	// Wait for both streams to be processed
	wg.Wait()

	// Wait for the command to finish and check exit status
	err = cmd.Wait()

	// either adviser runner has succeeded, but user job has non-zero exit
	// codes, or adviser runner failed to Wait() on the subprocess
	if err != nil {
		// Check if the error is an exit error
		if exitErr, ok := err.(*exec.ExitError); ok {
			return AdvrunSuccess, ExitMessage(fmt.Sprintf("UserJobStatus=%s (%d)", JobFailure, exitErr.ExitCode())), err
		}
		return AdvrunFailure, "Failed to Wait() on User Job Command", err
	}

	return AdvrunSuccess, ExitMessage(fmt.Sprintf("UserJobStatus=%s", JobSuccess)), err
}

func main() {
	if len(os.Args) < 2 {
		fmt.Println("Usage: program <command>")
		os.Exit(1)
	}

	_ = os.Setenv("ADVISER_NODE_RANK", os.Getenv("SKYPILOT_NODE_RANK"))
	_ = os.Setenv("ADVISER_NODE_IPS", os.Getenv("SKYPILOT_NODE_IPS"))
	_ = os.Setenv("ADVISER_NUM_NODES", os.Getenv("SKYPILOT_NUM_NODES"))
	_ = os.Setenv("ADVISER_NUM_GPUS_PER_NODE", os.Getenv("SKYPILOT_NUM_GPUS_PER_NODE"))

	if iface := getIface(); iface != "" {
		// Pin OpenMPI to the right NIC & disable IPv6 (eliminate need for --mca flags)
		_ = os.Setenv("OMPI_MCA_btl", "tcp,self")
		_ = os.Setenv("OMPI_MCA_btl_tcp_if_include", iface)
		_ = os.Setenv("OMPI_MCA_oob_tcp_if_include", iface)
		_ = os.Setenv("OMPI_MCA_oob_tcp_disable_family", "ipv6")
	}

	// Join arguments to handle commands with spaces and metacharacters
	command := strings.Join(os.Args[1:], " ")

	fmt.Printf("AdviserRunner::UserJobStatus=%s\n", "RUNNING")

	ctx := context.Background()
	eStat, eMsg, err := runCommand(ctx, command)

	// TODO: Get PID of the child process, and on a regular cadence (N configurable seconds?)
	// find out how much CPU and disk the process has consumed. If above a certain threshold,
	// report back job status is RUNNING, otherwise, report that it's IDLE.

	if eMsg != "" {
		fmt.Printf("AdviserRunner::%s\n", eMsg)
		os.Exit(1)
	}

	if eStat != AdvrunSuccess {
		fmt.Printf("AdviserRunner::Error: %v %v\n", eMsg, err)
		os.Exit(1)
	}
}

// Pick the default-route IPv4 interface (usually eth0 on AWS)
func getIface() string {
	output, err := exec.Command("sh", "-c", "ip -o -4 route show to default").Output()
	if err != nil {
		fmt.Printf("AdviserRunner::Warning: Failed to detect network interface: %v\n", err)
		return ""
	}

	x := strings.Split(string(output), " ")
	if len(x) < 5 {
		fmt.Printf("AdviserRunner::Warning: Failed to parse network interface: %v\n", string(output))
		return ""
	}

	return x[4]
}
